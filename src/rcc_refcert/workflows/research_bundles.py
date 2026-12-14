"""Single-run, self-contained research bundles and independent replay."""

import json
import math
import os
import tempfile
from pathlib import Path

from ..bounds.measurement_evidence import report_sources
from ..bounds.task_observations import REQUEST as TASK_REQUEST
from ..bounds.task_observations import (
    TASK_REVISION,
    _analyze_tasks,
    render_task_observations,
)
from ..bundle_storage import BundleFormatError
from . import reference_diagonal
from .api import producer
from .bundles import _read_workflow, _write_json_bundle, workflow_bundle_version
from .core import InputError, digest
from .task_definitions import reset_model, uniform_reference

REFERENCE_REQUEST = "rcc-refcert.reference-analysis-request"


def _current_revision(request):
    if request["schema"] == TASK_REQUEST:
        return TASK_REVISION
    return reference_diagonal.REVISION


def _calculate(request, limits=None, *, revision=None, diagonal_keys=None):
    if request.get("schema") == TASK_REQUEST:
        return _analyze_tasks(request, revision=revision or TASK_REVISION)
    if request.get("schema") == REFERENCE_REQUEST:
        from .reference_series import _analyze_reference

        return _analyze_reference(
            request,
            limits=limits,
            revision=revision or _current_revision(request),
            diagonal_keys=diagonal_keys,
        )
    raise InputError("no installed calculator for this research request")


def _index(request, result, revision=None):
    index = {
        "calculator_revision": revision or _current_revision(request),
        "request_schema": request["schema"],
        "request_version": request["schema_version"],
        "result_schema": result["schema"],
        "result_version": result["schema_version"],
        "result_digest": digest(result, document=True),
        "calculator": request["schema"],
        "dependencies": "all input data inline in request.json",
        "calculation_policy": (
            "exact_geometric_80_bits"
            if request["schema"] == TASK_REQUEST
            else result["numeric_policy"]
            if request["schema"] == REFERENCE_REQUEST
            else "unknown"
        ),
        "replay": "recalculate_from_archived_request",
    }
    if request["schema"] == TASK_REQUEST:
        if request.get("schema_version") in (2, 3, 4):
            index["calculation_policy"] = request["sampling"]["method"]
        defs = _definitions(request)
        index["definitions"] = defs
        index["definition_sha256"] = {k: digest(v) for k, v in defs.items()}
    return index


def _same(
    stored, fresh, field=None, *, archived=False, diagonal=False, diagonal_keys=()
):
    if type(stored) is not type(fresh):
        return False
    if isinstance(fresh, dict):
        if field is None:
            diagonal = fresh.get("numeric_policy") == "exact_diagonal_support_v1"
        return stored.keys() == fresh.keys() and all(
            (
                stored[k] == v
                if k in ("frames", "g_bits")
                else _same(
                    stored[k],
                    v,
                    k,
                    archived=archived,
                    diagonal=diagonal
                    or (field == "unique_states" and k in diagonal_keys),
                    diagonal_keys=diagonal_keys,
                )
            )
            for k, v in fresh.items()
        )
    if isinstance(fresh, list):
        return len(stored) == len(fresh) and all(
            _same(a, b, archived=archived, diagonal=diagonal)
            for a, b in zip(stored, fresh)
        )
    if type(fresh) is float:
        if diagonal and field in (
            "uniform_D_bits",
            "uniform_Dmax_unsmoothed_bits",
            "uniform_state_rcc",
        ):
            # A uniform reference is known from the dimension alone. A small
            # positive divergence cannot agree with zero or a negative value.
            return math.isclose(stored, fresh, rel_tol=1e-10, abs_tol=0.0)
        if field in ("transfer_defect_bits", "reference_charge_bits") or (
            not archived
            and (
                field in ("D_bits", "Dmax_unsmoothed_bits")
                or (diagonal and field == "mutual_information_bits")
            )
        ):
            # A fixed absolute tolerance would conflate zero and opposite signs.
            return math.isclose(stored, fresh, rel_tol=1e-10, abs_tol=0.0)
        return math.isclose(stored, fresh, rel_tol=1e-10, abs_tol=1e-10)
    return stored == fresh


def _same_structure(a, b, field=None):
    if isinstance(b, dict):
        return (
            isinstance(a, dict)
            and a.keys() == b.keys()
            and all(_same_structure(a[k], v, k) for k, v in b.items())
        )
    if isinstance(b, list):
        return (
            isinstance(a, list)
            and len(a) == len(b)
            and all(_same_structure(x, y) for x, y in zip(a, b))
        )
    if type(a) is type(b):
        return True
    if field in (
        "reference_charge_bits",
        "D_bits",
        "Dmax_unsmoothed_bits",
        "condition_estimate",
        "transfer_defect_bits",
        "D_roundoff_estimate_bits",
        "Dmax_roundoff_estimate_bits",
    ):
        return (a is None and type(b) is float) or (b is None and type(a) is float)
    return False


def _resolved(request, history, replay, revision):
    # Only revision 5 used the pre-screen binary64 calculation.
    if (
        request["schema"] != REFERENCE_REQUEST
        or request["numeric_policy"] == "exact_diagonal_support_v1"
        or revision == 5
    ):
        return True
    from .reference_replay import resolved_history

    return resolved_history(request, history, replay)


def save_research_bundle(path, request, result, *, overwrite=False, limits=None):
    """Validate the supplied result and atomically publish a portable schema-6 bundle."""
    diagonal_keys = set()
    fresh = _calculate(request, limits, diagonal_keys=diagonal_keys)
    if not _same(result, fresh, diagonal_keys=diagonal_keys) or not _resolved(
        request, result, fresh, _current_revision(request)
    ):
        raise InputError("supplied result differs from recalculation")
    return _write_json_bundle(
        path,
        request,
        result,
        version=6,
        kind=request["schema"],
        request_digest=_request_digest(request),
        author=producer(),
        index=_index(request, result),
        overwrite=overwrite,
    )


def _request_digest(request):
    return digest(request, document=True, task_counts=request["schema"] == TASK_REQUEST)


def _load(path):
    manifest, request, history = _read_workflow(path, version=6)
    if not isinstance(request, dict) or not isinstance(history, dict):
        raise BundleFormatError("expected request and result objects")
    if any(
        k not in obj for obj in (request, history) for k in ("schema", "schema_version")
    ):
        raise BundleFormatError("missing request or result identity")
    index = manifest.get("index")
    if not isinstance(index, dict):
        raise BundleFormatError("missing research calculator index")
    revision = index.get("calculator_revision")
    current = _current_revision(request)
    if request["schema"] == TASK_REQUEST:
        supported = range(6, current + 1)
    elif request.get("numeric_policy") == "exact_diagonal_support_v1":
        supported = range(5, current + 1)
    else:
        # Revisions 7 and 8 applied only to integer weights.
        supported = (5, 6, 9, 10, current)
    if type(revision) is not int or revision not in supported:
        raise BundleFormatError("unsupported recorded calculator revision")
    if (
        manifest["kind"] != request["schema"]
        or manifest["request_digest"] != _request_digest(request)
        or history.get("request_sha256") != manifest["request_digest"]
        or index != _index(request, history, revision)
    ):
        raise BundleFormatError("research bundle input or result binding mismatch")
    return manifest, request, history


def inspect_research_bundle(path):
    manifest, _request, history = _load(path)
    return {
        "schema": "rcc-refcert.bundle-inspection",
        "schema_version": 6,
        "kind": manifest["kind"],
        "producer": manifest["producer"],
        "record_consistency": "input_bindings_pass",
        "request_digest": manifest["request_digest"],
        "index": manifest["index"],
        "scientific_status": history.get("conclusion", history.get("analysis_state")),
        "recomputed": False,
    }


def verify_research_bundle(path, *, limits=None, tol=None):
    if tol is not None:
        raise InputError("schema 6 uses its recorded comparison policy")
    manifest, request, history = _load(path)
    # Identify strict diagonal states from the recalculated inputs, never
    # from a flag supplied in the archived result.
    diagonal_keys = set()
    fresh = _calculate(request, limits, diagonal_keys=diagonal_keys)
    revision = manifest["index"].get("calculator_revision", 1)
    current_revision = _current_revision(request)
    recorded = (
        fresh
        if revision == current_revision
        else _calculate(request, limits, revision=revision)
    )
    # Reference revision 9 introduced the strict near-zero policy.
    legacy = (
        revision < 9
        if request["schema"] == REFERENCE_REQUEST
        else revision != current_revision
    )
    recorded_keys = diagonal_keys if revision >= 10 else ()
    matched = _same(history, recorded, archived=legacy, diagonal_keys=recorded_keys)
    if (
        not matched
        and request["schema"] == REFERENCE_REQUEST
        and request["numeric_policy"] != "exact_diagonal_support_v1"
    ):
        from .reference_replay import comparable_reference_history

        # The scientific schema and object identities must match before comparing fields.
        if _same_structure(history, recorded):
            comparison = comparable_reference_history(history, recorded)
            matched = _same(
                comparison, recorded, archived=legacy, diagonal_keys=recorded_keys
            )
    # Check the unmodified history even when the direct comparison succeeded.
    matched = matched and _resolved(request, history, recorded, revision)
    precision = []
    if (
        not matched
        and request["schema"] == REFERENCE_REQUEST
        and _same_structure(history, fresh)
        and history["frames"] == fresh["frames"]
    ):
        from .reference_replay import precision_transitions

        precision = precision_transitions(history, fresh)
    return {
        **({"precision_transitions": precision} if precision else {}),
        **(
            {"acquisition_origin": request["acquisition"]["origin"]}
            if request.get("acquisition")
            else {}
        ),
        **({"report_sources": sources} if (sources := report_sources(request)) else {}),
        "replay_scope": "historical_result records the archived declarations; fresh_result gives the current interpretation and acquisition qualification",
        "calculator_revision": revision,
        "current_calculator_revision": current_revision,
        **(
            {
                "current_result_matches_archive": _same(
                    history, fresh, diagonal_keys=diagonal_keys
                )
                and _resolved(request, history, fresh, current_revision)
            }
            if revision != current_revision
            else {}
        ),
        "historical_result": history,
        "schema": "rcc-refcert.bundle-verification",
        "schema_version": 6,
        "kind": manifest["kind"],
        "producer": manifest["producer"],
        "record_consistency": "input_bindings_pass",
        "fresh_result": fresh,
        "historical_results_supported": matched,
        "fresh_verification": {"outcome": "pass" if matched else "mismatch"},
        "request_digest": manifest["request_digest"],
    }


def _definitions(request):
    event = request["observations"]["event"]
    if request["schema_version"] in (2, 3):
        return {"event.json": event}
    budget = request["budget"]
    model = budget["model"]
    if isinstance(model, str):
        model = reset_model(budget["width"])
    reference = budget.get("reference", uniform_reference(budget["width"]))
    return {"model.json": model, "reference.json": reference, "event.json": event}


def scaffold_next_batch(path, out):
    """Export reusable mathematics, resetting all batch-specific inputs and claims."""
    if workflow_bundle_version(path) != 6:
        raise InputError(
            "scaffold-next needs a schema-6 task-count bundle. "
            "Use rcc-refcert bundle verify to check this archive."
        )
    manifest, request, prior = _load(path)
    if request["schema"] != TASK_REQUEST:
        raise InputError(
            "scaffold-next needs a task-count bundle. This bundle contains a state-series analysis."
        )
    if not _same(
        prior,
        _calculate(request, revision=manifest["index"]["calculator_revision"]),
    ):
        raise InputError(
            "The archived result differs from recalculation. Check the bundle before reusing its definitions."
        )
    defs = manifest["index"]["definitions"]
    event = defs["event.json"]
    if request["schema_version"] == 4:
        next_request = {
            "schema": TASK_REQUEST,
            "schema_version": 4,
            "observations": {"event": event, "bit_mapping": None, "tasks": []},
            "budget": {**request["budget"], "target_id": None, "epsilon": None},
            "sampling": {
                "method": request["sampling"]["method"],
                "origin": None,
                "acquisition_id": None,
                "family_id": None,
                "planned_shots": dict.fromkeys(request["sampling"]["planned_shots"]),
                "risk_per_tail": request["sampling"]["risk_per_tail"],
                "fixed_n_iid": False,
                "selection_mode": "exploratory",
                "analysis_timing": "retrospective",
            },
            "calibration": {
                "id": None,
                "scope": None,
                "known_probes": False,
                "common_channel": False,
                "false_positive": None,
                "false_negative": None,
            },
        }
    elif request["schema_version"] == 3:
        design = request["design"]
        next_request = {
            "schema": TASK_REQUEST,
            "schema_version": 3,
            "observations": {"event": event, "bit_mapping": None, "tasks": []},
            "design": {
                **design,
                "groups": {
                    name: {**group, "task_ids": []}
                    for name, group in design["groups"].items()
                },
            },
            "sampling": {
                "method": request["sampling"]["method"],
                "acquisition_id": None,
                "family_id": None,
                "independent_fixed_tasks": False,
                "selection_mode": "exploratory",
                "analysis_timing": "retrospective",
            },
        }
    elif request["schema_version"] == 2:
        sampling = {
            k: request["sampling"][k]
            for k in ("method", "risk_per_tail", "independent_unit")
        }
        sampling.update(independent_fixed_units=False, selection_mode="exploratory")
        next_request = {
            "schema": TASK_REQUEST,
            "schema_version": 2,
            "observations": {"event": event, "bit_mapping": None, "tasks": []},
            "comparison": {"target_label": None, "reference_label": None, "pairs": []},
            "sampling": sampling,
        }
    else:
        sampling = {
            k: request["sampling"][k]
            for k in ("method", "target_risk", "reference_risk")
        }
        sampling.update(
            independent_fixed_tasks=False,
            event_selection_mode="exploratory",
            reference_pairing_basis="undeclared",
            analysis_timing="retrospective",
            frozen_method_source=None,
        )
        next_request = {
            "schema": TASK_REQUEST,
            "schema_version": 1,
            "observations": {
                "event": event,
                "bit_mapping": None,
                "tasks": [],
            },
            "budget": {
                **{
                    k: request["budget"][k]
                    for k in ("model", "reference", "width", "max_resets")
                    if k in request["budget"]
                },
                "target_id": None,
                "epsilon": None,
            },
            "sampling": sampling,
        }
    files = {
        **defs,
        "next_batch_request.json": next_request,
        "sources.json": {
            "previous_request_sha256": manifest["request_digest"],
            "definition_sha256": {k: digest(v) for k, v in defs.items()},
            "review": "Record the new target, planned shots, probe counts and calibration conditions. A cost claim also needs evidence bounding the residual measurement biases for this batch."
            if request["schema_version"] == 4
            else "Record the acquisition ID, family ID, task IDs for each group, and bit mapping. Use the new sampling plan to check the weights, tail risks and when the comparisons were chosen."
            if request["schema_version"] == 3
            else "Enter the arm labels and planned pairs. Identify the independent sampling unit. Use sampling.method_timing to record when the analysis method was chosen."
            if request["schema_version"] == 2
            else "Enter the target, tolerance, task counts and bit mapping for this batch. Record sampling.analysis_role. Set sampling.analysis_timing to prospective only when the analysis method and both tail risks were fixed before acquisition. Cite the dated protocol in sampling.frozen_method_source. Confirm the common measurement and supply the new batch's bias evidence for a model-level decision.",
        },
    }
    dest = Path(out)
    if dest.exists():
        raise FileExistsError(
            f"{dest} already exists. Choose a new directory for this batch."
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as parent:
        staged = Path(parent) / "batch"
        staged.mkdir()
        for name, data in files.items():
            (staged / name).write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        if dest.exists():
            raise FileExistsError(
                f"{dest} already exists. Choose a new directory for this batch."
            )
        os.rename(staged, dest)
    return {
        **(
            {"design_kind": "finite_calibration"}
            if request["schema_version"] == 4
            else {}
        ),
        **({"design_kind": "fixed_mixtures"} if request["schema_version"] == 3 else {}),
        "directory": str(dest),
        "files": sorted(files),
        "definition_sha256": files["sources.json"]["definition_sha256"],
    }


def render_bundle_summary(report):
    if "fresh_result" not in report:
        kind = (
            "task-count analysis"
            if report["kind"] == TASK_REQUEST
            else "state-series analysis"
        )
        return (
            f"Archived {kind}. The input and result match the checksums in the manifest.\n"
            "Run rcc-refcert bundle verify on this file to recalculate the result.\n"
        )
    result = report["fresh_result"]
    if report["kind"] == TASK_REQUEST:
        summary = render_task_observations(
            result,
            origin=report.get("acquisition_origin"),
            sources=report.get("report_sources"),
        )
    else:
        from .reference_series import render_reference

        summary = render_reference(result)
    revision = report["calculator_revision"]
    reproduced = report["fresh_verification"]["outcome"] == "pass"
    header = (
        f"Calculator revision {revision} reproduced the archived result."
        if reproduced
        else f"Calculator revision {revision} gave a result that differs from the archive."
    )
    if report.get("current_result_matches_archive") is False:
        header += f" Current calculator revision {report['current_calculator_revision']} gives the updated interpretation below."
    for change in report.get("precision_transitions", []):
        fields = ", ".join(change["crossed"])
        also = ", ".join(change["reproduced"]) or "none"
        header += f"\n{change['region']} at {change['coordinate']}: precision threshold crossed for {fields}. Reproduced quantities: {also}."
    return header + "\n" + summary
