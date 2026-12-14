"""Resolve reusable task definitions once, before computing or archiving inputs."""

import re
from copy import deepcopy
from pathlib import Path

from ..bounds.contracts import canonical_hash, keys, text
from ..bounds.scalar import BudgetError, InputError, require_int
from .core import read_json
from .task_events import named_axes


def reset_model(width):
    return {
        "id": "paid_pure_reset_v1",
        "width": width,
        "reference": "uniform",
        "free": "fixed-width unital CPTP",
        "paid": "one single-qubit pure reset per slot",
        "free_pure_ancillas": False,
        "postselection": False,
        "output": "unconditional normalized state",
        "quantifier": "fixed/pathwise",
        "proof": "Unital free operations preserve the uniform state. One single-qubit pure reset maps the uniform state to at most twice itself in operator order. Positivity and induction give rho <= 2^k I/d after at most k resets.",
    }


def uniform_reference(width):
    return {
        "id": "uniform",
        "width": width,
        "state": "I / 2^width",
        "source": "paid_pure_reset_v1",
    }


def _seed(kind, name, params, width):
    if (kind, name) in (("model", "paid_pure_reset_v1"), ("reference", "uniform")):
        keys(params, set(), name)
        width = require_int(width, "definition width", 1)
        return reset_model(width) if kind == "model" else uniform_reference(width)
    if kind == "event" and name == "even_parity_chain":
        keys(params, {"groups"}, name)
        groups = params["groups"]
        if not isinstance(groups, list) or not 1 <= len(groups) <= 1023:
            raise InputError(
                "even_parity_chain.groups: supply one to 1023 groups of named bits"
            )
        return {
            "all_of": [
                {"axes": named_axes(group), "parity": "even"} for group in groups
            ]
        }
    if kind == "event" and name in ("exact_bitstring", "ghz_z_support"):
        required = {"axes", "bitstring"} if name == "exact_bitstring" else {"axes"}
        keys(params, required, name)
        axes = named_axes(params["axes"])
        if name == "exact_bitstring":
            bits = params["bitstring"]
            if (
                not isinstance(bits, str)
                or len(bits) != len(axes)
                or set(bits) - {"0", "1"}
            ):
                raise InputError("exact_bitstring.bitstring must match the named axes")
            accepted = [bits]
        else:
            accepted = ["0" * len(axes), "1" * len(axes)]
        return {"axes": axes, "accepted": accepted}
    raise InputError(f"unknown built-in {kind} definition {name!r}")


def _read_definition(path, sources):
    try:
        with path.open("rb") as stream:
            raw = stream.read(2_000_001)
    except FileNotFoundError as exc:
        raise InputError(f"definition file does not exist: {path}") from exc
    if len(raw) > 2_000_000:
        raise BudgetError("definition exceeds the 2 MB input budget")
    if sources is not None:
        sources.append(path)
    obj = read_json(raw)
    if not isinstance(obj, dict):
        raise InputError(f"{path.name}: expected a JSON definition object")
    return obj


def load_task_definition(
    kind, spec, *, width=None, defs_dir=None, base_dir=None, _sources=None
):
    """Expand an inline definition, JSON file, local name or parameterized seed."""
    if kind not in ("model", "reference", "event"):
        raise InputError("definition kind must be model, reference or event")
    if isinstance(spec, dict) and "use" not in spec:
        return deepcopy(spec)
    params = {}
    if isinstance(spec, dict):
        keys(spec, {"use"}, f"{kind} definition", {"parameters"})
        params = spec.get("parameters", {})
        spec = spec["use"]
    name = text(spec, f"{kind} definition")
    if name.startswith("builtin:"):
        return _seed(kind, name[8:], params, width)
    if name.endswith(".json"):
        path = Path(base_dir or ".") / name
    else:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise InputError(
                f"{kind}: use a short name, builtin:<name>, or a .json file path"
            )
        if defs_dir is not None and not Path(defs_dir).is_dir():
            raise InputError(
                f"defs_dir: expected an existing definition directory: {defs_dir}"
            )
        path = Path(defs_dir) / (name + ".json") if defs_dir is not None else None
        if path is None or not path.exists():
            return _seed(kind, name, params, width)
    data = _read_definition(path, _sources)
    if set(data) == {"template"}:
        return _seed(kind, text(data["template"], "template"), params, width)
    if "use" in data:
        raise InputError(
            f"{path.name}: supply a concrete definition or a template name"
        )
    keys(params, set(), f"{kind} definition parameters for a concrete file")
    return data


def check_reset_definitions(budget, width):
    """The 2^k calculator is valid only for its proved model and reference."""
    model = budget["model"]
    # Compare the canonical typed contents: True and 1 compare equal in Python.
    if model != "paid_pure_reset_v1" and canonical_hash(model) != canonical_hash(
        reset_model(width)
    ):
        raise InputError(
            "budget.model: the reset bound requires the proved fixed-width paid_pure_reset_v1 definition"
        )
    if "reference" in budget and canonical_hash(budget["reference"]) != canonical_hash(
        uniform_reference(width)
    ):
        raise InputError(
            "budget.reference: the reset bound requires the matching uniform reference"
        )


def prepare_task_request(request, *, defs_dir=None, base_dir=None, _sources=None):
    """Return a closed request. Relative JSON paths use base_dir (default current directory)."""
    if (
        not isinstance(request, dict)
        or request.get("schema") != "rcc-refcert.task-observation-request"
    ):
        raise InputError("task definitions require a task-observation request")
    budget = request.get("budget")
    obs = request.get("observations")
    if not isinstance(obs, dict):
        raise InputError("supply an observations object")
    if request.get("schema_version") in (2, 3):
        event = load_task_definition(
            "event",
            obs.get("event"),
            defs_dir=defs_dir,
            base_dir=base_dir,
            _sources=_sources,
        )
        return {**request, "observations": {**obs, "event": event}}
    if not isinstance(budget, dict) or not isinstance(obs, dict):
        raise InputError("supply budget and observations objects")
    width = require_int(budget.get("width"), "budget.width", 1)
    options = {
        "width": width,
        "defs_dir": defs_dir,
        "base_dir": base_dir,
        "_sources": _sources,
    }
    budget = dict(budget)
    # Original schema-6 requests used the bare model string in their archived digest.
    if defs_dir is not None or budget.get("model") != "paid_pure_reset_v1":
        budget["model"] = load_task_definition("model", budget.get("model"), **options)
    if "reference" in budget:
        budget["reference"] = load_task_definition(
            "reference", budget["reference"], **options
        )
    check_reset_definitions(budget, width)
    event = load_task_definition("event", obs.get("event"), **options)
    return {**request, "budget": budget, "observations": {**obs, "event": event}}
