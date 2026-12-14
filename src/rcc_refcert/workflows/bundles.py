"""Schema-2 workflow archives with bounded parsing and independent replay."""

from __future__ import annotations

import hashlib
import os
import stat
import tempfile
import zipfile
import zlib
from fractions import Fraction
from pathlib import Path

from .._version import __version__
from ..bounds.task_observations import REQUEST as TASK_REQUEST
from ..bundle_storage import (
    FORMAT,
    MAX_ARCHIVE_BYTES,
    MAX_MANIFEST_BYTES,
    MAX_UNCOMPRESSED_BYTES,
    BundleFormatError,
    _preflight_directory,
    _read_json,
    _read_member,
)
from ..limits import ResourceLimitError
from .api import (
    _analyze_cost,
    _point,
    compose_interval,
    normalize_cost_request,
    producer,
)
from .core import (
    MAX_JSON_BYTES,
    TASK_REQUEST_BYTES,
    InputError,
    WorkflowLimits,
    canonical_bytes,
    check_size,
    digest,
    exact,
    json_value,
    keys,
    mapping,
    read_json,
    require_int,
    text,
)
from .gain import exclude_budgets, spectral_threshold
from .states import StateInput


def _manifest(path):
    """Read only bounded container metadata; legacy validation still runs later."""
    with Path(path).open("rb") as stream:
        if os.fstat(stream.fileno()).st_size > MAX_ARCHIVE_BYTES:
            raise BundleFormatError("archive byte budget exceeded")
        try:
            _preflight_directory(stream)
            with zipfile.ZipFile(stream) as archive:
                items = [i for i in archive.infolist() if i.filename == "manifest.json"]
                if len(items) != 1 or items[0].file_size > MAX_MANIFEST_BYTES:
                    raise BundleFormatError("missing, duplicate or oversized manifest")
                result = _read_json(_read_member(archive, items[0], items[0].file_size))
        except (
            zipfile.BadZipFile,
            zlib.error,
            EOFError,
            RuntimeError,
            OverflowError,
        ) as exc:
            raise BundleFormatError("invalid archive bytes") from exc
    if (
        not isinstance(result, dict)
        or result.get("format") != FORMAT
        or type(result.get("schema_version")) is not int
        or result["schema_version"] not in (1, 2, 3, 4, 5, 6)
    ):
        raise BundleFormatError("unsupported analysis-bundle schema")
    return result


def workflow_bundle_version(path):
    return _manifest(path)["schema_version"]


def _read_workflow(path, *, version=2):
    manifest = _manifest(path)
    keys(
        manifest,
        {
            "format",
            "schema_version",
            "kind",
            "producer",
            "members",
            "request_digest",
            "manifest_sha256",
        },
        optional={"index"} if version == 6 else set(),
        name="workflow manifest",
    )
    if manifest["schema_version"] != version:
        raise BundleFormatError(f"expected bundle schema {version}")
    if manifest["manifest_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    ):
        raise BundleFormatError("workflow manifest digest mismatch")
    if not isinstance(manifest["members"], dict) or set(manifest["members"]) != {
        "request.json",
        "history.json",
    }:
        raise BundleFormatError("workflow member contract mismatch")
    with Path(path).open("rb") as stream:
        _preflight_directory(stream)
        with zipfile.ZipFile(stream) as archive:
            infos = archive.infolist()
            names = [i.filename for i in infos]
            if len(names) != 3 or set(names) != {
                "manifest.json",
                "request.json",
                "history.json",
            }:
                raise BundleFormatError("unexpected or duplicate workflow member")
            if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED_BYTES:
                raise BundleFormatError("workflow uncompressed size budget exceeded")
            payloads = {}
            for info in infos:
                if (
                    stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
                    or info.flag_bits & 1
                    or info.compress_type
                    not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                ):
                    raise BundleFormatError(
                        "unsupported workflow member type or compression"
                    )
                if info.filename == "manifest.json":
                    continue
                large_request = (
                    version == 6
                    and manifest["kind"] == TASK_REQUEST
                    and info.filename == "request.json"
                )
                member_limit = TASK_REQUEST_BYTES if large_request else MAX_JSON_BYTES
                if info.file_size > member_limit:
                    raise BundleFormatError("workflow JSON member byte budget exceeded")
                try:
                    data = _read_member(archive, info, info.file_size)
                except (
                    zipfile.BadZipFile,
                    zlib.error,
                    EOFError,
                    RuntimeError,
                    OverflowError,
                ) as exc:
                    raise BundleFormatError(
                        f"invalid archive member: {info.filename}"
                    ) from exc
                descriptor = keys(
                    manifest["members"][info.filename],
                    {"sha256", "bytes"},
                    name="member",
                )
                if (
                    descriptor["bytes"] != len(data)
                    or descriptor["sha256"] != hashlib.sha256(data).hexdigest()
                ):
                    raise BundleFormatError("workflow member digest or size mismatch")
                payloads[info.filename] = read_json(
                    data, document=True, task_counts=large_request
                )
    if version == 6:
        return manifest, payloads["request.json"], payloads["history.json"]
    if version in (3, 4, 5):
        request = payloads["request.json"]
        if (
            manifest["kind"]
            != {3: "fixed_effect_counts", 4: "pvm_windows", 5: "finite_study"}[version]
            or digest(request) != manifest["request_digest"]
        ):
            raise BundleFormatError("counts request identity or kind mismatch")
        return manifest, request, payloads["history.json"]
    request = keys(
        payloads["request.json"], {"original", "effective"}, name="saved request"
    )
    history = mapping(payloads["history.json"], "workflow history")
    mapping(request["effective"], "saved effective request")
    if manifest["request_digest"] != digest(request["effective"]):
        raise BundleFormatError("workflow effective request digest mismatch")
    if manifest["kind"] != request["effective"].get("kind"):
        raise BundleFormatError("workflow request kind mismatch")
    return manifest, request, history


def _check_replayed_gain_bound(saved, replayed, recorded_limits, limits):
    if saved == replayed:
        return
    rows = replayed["rows"]
    saved_rows = saved.get("rows") if isinstance(saved, dict) else None
    if isinstance(saved_rows, list) and saved_rows[: len(rows)] == rows:
        if (
            replayed["stop_reason"] == "update_budget"
            and limits.max_dp_updates < recorded_limits.max_dp_updates
        ):
            updates = require_int(saved.get("updates"), "history gain updates")
            if updates <= recorded_limits.max_dp_updates:
                check_size("dp_updates", updates, limits.max_dp_updates)
        if (
            replayed["stop_reason"] == "arithmetic_budget"
            and limits.max_fraction_bits < recorded_limits.max_fraction_bits
        ):
            # The next product needs at least one more bit than the recipient allows.
            raise ResourceLimitError(
                "fraction_bits", limits.max_fraction_bits + 1, limits.max_fraction_bits
            )
    raise InputError(
        "history: dynamic-program history is inconsistent with its coefficients"
    )


def _check_cost_history(history, *, limits):
    effective = history["effective_request"]
    _, _, model, target, _, core = normalize_cost_request(effective, limits=limits)
    core_digest = digest(core)
    expected = {"request": digest(effective), "task_core": core_digest, **core}
    if history["digests"] != expected:
        raise InputError("history: complete task or request binding mismatch")
    selection = history.get("gain_selection")
    if "gain_selection" in history or history["producer"].get("version") == __version__:
        selection = keys(
            selection, {"source", "outcome"}, {"submitted"}, "history.gain_selection"
        )
        original = history["original_request"]
        submitted = original.get("gain_certificate", "auto") != "auto"
        system_source = "preset" if "preset" in original["model"] else "reference"
        rejected = selection.get("submitted")
        if "submitted" in selection and (
            not submitted
            or original.get("on_gain_failure") != "auto"
            or mapping(rejected, "history.gain_selection.submitted").get("source")
            != "user"
            or rejected.get("outcome") not in ("invalid", "failed")
            or not isinstance(rejected.get("message"), str)
            or not rejected["message"]
        ):
            raise InputError(
                "history: certificate fallback differs from the submitted request"
            )
        expected_source = "user" if submitted and rejected is None else system_source
        if (
            selection["source"] == "saved_certificate"
            and history.get("artifact_role") == "recipient_revalidation"
            and rejected is None
        ):
            expected_source = "saved_certificate"
        if (
            selection.get("source") != expected_source
            or selection.get("outcome") != "pass"
        ):
            raise InputError(
                "history: gain certificate source or verification outcome differs"
            )
    cert = mapping(history.get("gain_certificate"), "history.gain_certificate")
    proposal = mapping(effective.get("gain_certificate"), "effective gain certificate")
    if any(
        cert.get(k) != proposal.get(k)
        for k in ("model_digest", "envelopes", "initial_coefficient", "coefficients")
    ):
        raise InputError("history: gain evidence differs from the effective request")
    if cert.get("model_digest") != model.content_digest:
        raise InputError("history: gain certificate belongs to another model")
    verification = mapping(cert.get("verification"), "history gain verification")
    if verification.get("outcome") != "pass":
        raise InputError("history: a strict lower bound needs a passing gain check")
    if exact(verification.get("initial_minimum_exact")) > exact(
        cert["initial_coefficient"]
    ):
        raise InputError("history: initial coefficient contradicts its stored check")
    checks = verification.get("checks", [])
    if not isinstance(checks, list) or len(checks) != sum(
        map(len, model.actions.values())
    ):
        raise InputError("history: local gain check count mismatch")
    seen = set()
    for check in checks:
        mapping(check, "history gain check")
        pair = (
            text(check.get("syntax"), "check.syntax"),
            text(check.get("action"), "check.action"),
        )
        if pair in seen or pair[0] not in model.actions:
            raise InputError("history: repeated or unknown local gain check")
        action = model.lookup(*pair)
        expected_role = "halt" if action["successor"] is None else "continue"
        if (
            check["outcome"] != "pass"
            or check["role"] != expected_role
            or exact(check["minimum_exact"]) < 0
            or exact(check["minimum_exact"]) > exact(check["supplied_exact"])
            or check["supplied_exact"] != cert["coefficients"][pair[0]][pair[1]]
        ):
            raise InputError(
                "history: gain coefficient contradicts its stored local check"
            )
        seen.add(pair)
    if len(history["candidates"]) != len(effective["candidates"]):
        raise InputError("history: candidate count mismatch")
    epsilon = exact(effective["epsilon"])
    for saved, raw in zip(history["candidates"], effective["candidates"]):
        if (
            saved["id"] != raw["id"]
            or saved["target_digest"] != target.content_digest
            or saved["model_digest"] != model.content_digest
        ):
            raise InputError("history: candidate object bindings mismatch")
        if saved["legality"] == "pass":
            syntax, bits = model.start, ""
            for name in raw["action_names"]:
                if syntax is None:
                    raise InputError("history: candidate has actions after halt")
                action = model.lookup(syntax, name)
                syntax = action["successor"]
                bits += action["codeword"]
            if (
                syntax is not None
                or bits != raw["codeword"]
                or saved["slots"] != len(raw["action_names"])
            ):
                raise InputError("history: accepted word or charged cost mismatch")
            output = StateInput.from_dict(saved["output"], limits=limits)
            if (
                output.kind != "diagonal_exact"
                or output.subsystem_dims != model.dims
                or output.subsystem_labels != model.labels
            ):
                raise InputError("history: candidate output layout mismatch")
            distance = (
                sum((abs(a - b) for a, b in zip(output.data, target.data)), Fraction(0))
                / 2
            )
            if exact(saved["trace_distance_exact"]) != distance or saved[
                "target_satisfied"
            ] != (distance <= epsilon):
                raise InputError(
                    "history: stored candidate error or feasibility is inconsistent"
                )
            trajectory = saved.get("trajectory", [])
            if trajectory:
                if len(trajectory) != len(raw["action_names"]) + 1:
                    raise InputError("history: candidate trajectory length mismatch")
                for index, step in enumerate(trajectory):
                    if (
                        step["step"] != index
                        or step["slots"] != index
                        or step["action"]
                        != (raw["action_names"][index - 1] if index else None)
                    ):
                        raise InputError(
                            "history: trajectory step, action or cost mismatch"
                        )
                    state = StateInput.from_dict(step["state"], limits=limits)
                    if (state.subsystem_dims, state.subsystem_labels) != (
                        model.dims,
                        model.labels,
                    ):
                        raise InputError("history: trajectory axes mismatch")
                if trajectory[-1]["state"]["data"] != saved["output"]["data"]:
                    raise InputError(
                        "history: trajectory endpoint differs from candidate output"
                    )
        elif (
            saved["legality"] != "fail"
            or saved["target_satisfied"]
            or saved["slots"] is not None
        ):
            raise InputError("history: invalid candidate status")
    bound = mapping(history.get("gain_bound"), "history.gain_bound")
    q = spectral_threshold(target.data, epsilon, model.limits)
    if exact(bound["threshold_exact"]) != q:
        raise InputError("history: spectral threshold disagrees with the full target")
    # Scalar bookkeeping is checked without re-running any physical channel.
    recorded_limits = WorkflowLimits.from_value(effective.get("limits"))
    scalar = exclude_budgets(model, cert, q, effective["max_cost"])
    _check_replayed_gain_bound(bound, scalar, recorded_limits, limits)
    upper = min(
        (r["slots"] for r in history["candidates"] if r["target_satisfied"]),
        default=None,
    )
    cost = compose_interval(
        bound["integer_lower_bound_slots"],
        upper,
        core_digest=core_digest,
        epsilon=epsilon,
    )
    if (
        any(history["cost"].get(k) != v for k, v in cost.items())
        or history["decision"] != cost["decision"]
    ):
        raise InputError(
            "history: cost interval or decision is inconsistent with its endpoints"
        )
    expected_ids = [
        r["id"]
        for r in history["candidates"]
        if r["target_satisfied"] and r["slots"] == upper
    ]
    if (
        history["cost"].get("upper_witness_ids") != expected_ids
        or history["cost"].get("lower_route") != "exact_gain_budget"
    ):
        raise InputError("history: cost endpoint provenance mismatch")
    if len(history["epsilon_scan"]) != len(effective["epsilon_values"]):
        raise InputError("history: tolerance scan count mismatch")
    for point, e in zip(history["epsilon_scan"], effective["epsilon_values"]):
        if not isinstance(point, dict):
            raise InputError("history: tolerance scan evidence is inconsistent")
        ecost, ebound, ewitnesses = _point(
            model,
            target,
            cert,
            history["candidates"],
            exact(e),
            effective["max_cost"],
            core_digest,
            compact=True,
        )
        expected = {
            "request_digest": digest({**effective, "epsilon": e, "epsilon_values": []}),
            "epsilon_exact": e,
            "cost": ecost,
            "gain_bound": ebound,
            "candidates": ewitnesses,
        }
        if point != expected:
            _check_replayed_gain_bound(
                point.get("gain_bound"), ebound, recorded_limits, limits
            )
            raise InputError("history: tolerance scan evidence is inconsistent")
    if history["execution"]["state"] == "completed" and (
        not bound["completed"]
        or any(not p["gain_bound"]["completed"] for p in history["epsilon_scan"])
        or any(
            c.get("trajectory_status") == "resource_limited"
            for c in history["candidates"]
        )
    ):
        raise InputError("history: resource-limited analysis claims completion")


def check_workflow_history(history, *, limits=None):
    limits = WorkflowLimits.from_value(limits)
    json_value(history, document=True, _copy=False)
    if (
        not isinstance(history, dict)
        or history.get("schema") != "rcc-refcert.workflow-result"
        or type(history.get("schema_version")) is not int
        or history["schema_version"] != 1
    ):
        raise InputError("history: unsupported workflow result")
    required = {
        "effective_request",
        "original_request",
        "digests",
        "execution",
        "decision",
        "producer",
        "kind",
    }
    if not required <= set(history):
        raise InputError("history: required workflow fields are missing")
    for field in (
        "original_request",
        "effective_request",
        "execution",
        "digests",
        "producer",
    ):
        mapping(history[field], f"history.{field}")
    text(history["producer"].get("version"), "history.producer.version")
    if history["kind"] == "cost_analysis":
        mapping(history.get("cost"), "history.cost")
        if not isinstance(history.get("candidates"), list):
            raise InputError("history.candidates: expected a list of candidate records")
        for candidate in history["candidates"]:
            mapping(candidate, "history candidate")
        if not isinstance(history.get("epsilon_scan"), list):
            raise InputError(
                "history.epsilon_scan: expected a list of tolerance points"
            )
    if history["kind"] != history["effective_request"].get("kind"):
        raise InputError("history: request kind mismatch")
    if history["execution"].get("state") not in ("completed", "partial"):
        raise InputError("history: invalid execution state")
    # Re-expand declarative inputs to check raw/effective object relationships.
    # This does not run any channel or create a new scientific result.
    recorded = WorkflowLimits.from_value(history["effective_request"].get("limits"))
    limits = recorded.restricted_by(limits)
    if history["kind"] == "window_analysis":
        from .windows import normalize_window_request

        raw_effective = normalize_window_request(
            history["original_request"], limits=limits
        )[1]
    elif history["effective_request"].get("mode") == "numerical":
        from .numerical import normalize_numerical_request

        raw_effective = normalize_numerical_request(
            history["original_request"], limits=limits
        )[1]
    else:
        raw_effective = normalize_cost_request(
            history["original_request"], limits=limits
        )[1]
    # Runtime ceilings constrain work; they do not rewrite the author's identity.
    raw_effective["limits"] = recorded.as_dict()
    for key, value in raw_effective.items():
        if key != "gain_certificate" and history["effective_request"].get(key) != value:
            raise InputError(
                "history: original and effective requests describe different objects"
            )
    if history["kind"] == "cost_analysis":
        if history["effective_request"].get("mode") == "numerical":
            from .numerical import check_numerical_history

            check_numerical_history(history, limits=limits)
        else:
            _check_cost_history(history, limits=limits)
    elif history["kind"] == "window_analysis":
        from .windows import check_window_history

        check_window_history(history, limits=limits)
    else:
        raise InputError("history: unsupported workflow kind")
    nested = history.get("windows")
    if isinstance(nested, dict) and nested.get("kind") == "window_analysis":
        check_workflow_history(nested, limits=limits)
        known = {
            f"{c['id']}:{step['step']}": step
            for c in history["candidates"]
            for step in c["trajectory"]
        }
        for record in nested["effective_request"]["states"]:
            if record["id"] not in known or any(
                record[k] != known[record["id"]][k]
                for k in ("step", "slots", "action", "state")
            ):
                raise InputError(
                    "history: windows do not belong to the saved candidate trajectory"
                )


def save_workflow_bundle(
    path, request, result, *, overwrite=False, defs_dir=None, base_dir=None, limits=None
):
    """Save the request and its result so a recipient can repeat the calculation.

    For task counts, definitions loaded from files are stored with the request.
    If a state series needed higher resource limits, pass those limits when saving it.
    """
    from .research_bundles import REFERENCE_REQUEST, TASK_REQUEST, save_research_bundle

    if isinstance(request, dict) and request.get("schema") == TASK_REQUEST:
        from .cli import validate_output_paths
        from .task_definitions import prepare_task_request

        sources = []
        request = prepare_task_request(
            request, defs_dir=defs_dir, base_dir=base_dir, _sources=sources
        )
        validate_output_paths(sources, [Path(path)])
    elif defs_dir is not None or base_dir is not None:
        raise InputError("definition paths require a task-observation request")
    if isinstance(request, dict) and request.get("schema") in (
        REFERENCE_REQUEST,
        TASK_REQUEST,
    ):
        return save_research_bundle(
            path, request, result, overwrite=overwrite, limits=limits
        )
    if isinstance(request, dict) and request.get("schema") in (
        "rcc-refcert.pvm-windows",
        "rcc-refcert.finite-study",
    ):
        return save_measurement_bundle(path, request, result, overwrite=overwrite)
    effective = mapping(
        mapping(result, "result").get("effective_request"), "effective_request"
    )
    limits = WorkflowLimits.from_value(effective.get("limits"))
    check_workflow_history(result, limits=limits)
    window = result if result["kind"] == "window_analysis" else result.get("windows")
    if isinstance(window, dict) and window.get("kind") == "window_analysis":
        from .windows import _analyze_windows, diagonal_readings_match

        diagonal_ids = set()
        current = _analyze_windows(
            window["effective_request"], limits=limits, diagonal_ids=diagonal_ids
        )
        if not diagonal_readings_match(window, current, diagonal_ids):
            raise InputError(
                "history: diagonal window result differs from recalculation"
            )
        revision = window.get("diagonal_calculator_revision", 10)
        if diagonal_ids and revision != current["diagonal_calculator_revision"]:
            # A missing revision names the original window arithmetic.
            try:
                recorded = _analyze_windows(
                    window["effective_request"], limits=limits, revision=revision
                )
            except (ValueError, ArithmeticError) as exc:
                raise InputError(
                    "history: cannot replay recorded window revision"
                ) from exc
            if not diagonal_readings_match(window, recorded, diagonal_ids):
                raise InputError(
                    "history: diagonal readings disagree with recorded revision"
                )
    if digest(request) != digest(result["original_request"]):
        raise InputError(
            "save: supplied request differs from the analyzed original request"
        )
    request_data = {
        "original": json_value(request),
        "effective": result["effective_request"],
    }
    return _write_json_bundle(
        path,
        request_data,
        result,
        version=2,
        kind=result["kind"],
        request_digest=digest(result["effective_request"]),
        author=result["producer"],
        overwrite=overwrite,
    )


def _write_json_bundle(
    path,
    request_data,
    result,
    *,
    version,
    kind,
    request_digest,
    author,
    overwrite,
    index=None,
):
    task_counts = version == 6 and kind == TASK_REQUEST
    members = {
        "request.json": canonical_bytes(
            request_data, document=True, task_counts=task_counts
        ),
        "history.json": canonical_bytes(result, document=True),
    }
    manifest = {
        "format": FORMAT,
        "schema_version": version,
        "kind": kind,
        "producer": author,
        "members": {
            k: {"sha256": hashlib.sha256(v).hexdigest(), "bytes": len(v)}
            for k, v in members.items()
        },
        "request_digest": request_digest,
    }
    if index is not None:
        manifest["index"] = index
    manifest["manifest_sha256"] = digest(manifest)
    manifest_data = canonical_bytes(manifest)
    if len(manifest_data) > MAX_MANIFEST_BYTES:
        raise BundleFormatError("workflow manifest byte budget exceeded")
    if len(manifest_data) + sum(map(len, members.values())) > MAX_UNCOMPRESSED_BYTES:
        raise BundleFormatError("workflow uncompressed size budget exceeded")
    destination = Path(path)
    if destination.exists() and not overwrite:
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=".rcc-workflow-", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            with zipfile.ZipFile(
                stream, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                archive.writestr("manifest.json", manifest_data)
                for name, data in members.items():
                    archive.writestr(name, data)
            stream.flush()
            os.fsync(stream.fileno())
        if os.path.getsize(temporary) > MAX_ARCHIVE_BYTES:
            raise BundleFormatError("workflow archive byte budget exceeded")
        if overwrite:
            os.replace(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def inspect_workflow_bundle(path, *, limits=None):
    limits = WorkflowLimits.from_value(limits)
    manifest, request, history = _read_workflow(path)
    if request["original"] != history.get("original_request") or request[
        "effective"
    ] != history.get("effective_request"):
        raise InputError(
            "history: raw or effective request differs from the saved input"
        )
    check_workflow_history(history, limits=limits)
    manifest_producer = mapping(manifest["producer"], "manifest.producer")
    text(manifest_producer.get("version"), "manifest.producer.version")
    # Early schema-2 writers recorded the packaging environment in the manifest.
    # Keep both declarations visible when inspecting such an archive.
    return {
        "schema": "rcc-refcert.bundle-inspection",
        "schema_version": 2,
        "kind": manifest["kind"],
        "producer": history["producer"],
        **(
            {"manifest_producer": manifest_producer}
            if manifest_producer != history["producer"]
            else {}
        ),
        "record_consistency": "pass",
        "physical_revalidation": "not_run",
        "historical_decision": history["decision"],
        "request_digest": manifest["request_digest"],
        "request_count": 1,
    }


def _scientific_result(result):
    selected = {
        k: result.get(k)
        for k in (
            "kind",
            "decision",
            "evidence",
            "cost",
            "gain_certificate",
            "gain_bound",
            "candidates",
            "epsilon_scan",
            "windows",
            "profiles",
            "reference",
            "diagnostics",
        )
    }
    # Older cost bundles embed a window result whose R-structon unit was implicit.
    windows = selected["windows"]
    if isinstance(windows, dict) and windows.get("kind") == "window_analysis":
        selected["windows"] = {"rcc_main_term_unit": "st_R", **windows}
    # History validation checks each digest against its own effective request.
    # Recipient resource limits are part of that identity.
    if selected["epsilon_scan"]:
        selected["epsilon_scan"] = [
            {k: v for k, v in point.items() if k != "request_digest"}
            for point in selected["epsilon_scan"]
        ]

    def stable(value):
        if isinstance(value, dict):
            return {
                k: stable(v)
                for k, v in value.items()
                if k
                not in {
                    "run_id",
                    "producer",
                    "source_revision",
                    "diagonal_calculator_revision",
                    "artifact_role",
                    "original_request",
                    "effective_request",
                }
            }
        if isinstance(value, list):
            return [stable(v) for v in value]
        return value

    return stable(selected)


def verify_workflow_bundle(path, *, limits=None, tol=None):
    limits = WorkflowLimits.from_value(limits)
    inspection = inspect_workflow_bundle(path, limits=limits)
    manifest, request, history = _read_workflow(path)
    if tol is not None:
        raise InputError(
            "workflow verification: use the saved numerical policy; a changed policy is a separately identified analysis"
        )
    recorded = WorkflowLimits.from_value(request["effective"].get("limits"))
    limits = recorded.restricted_by(limits)
    from .windows import _analyze_windows, _close, diagonal_readings_match

    diagonal_ids = set()
    nested = manifest["kind"] == "cost_analysis"
    if nested:
        # New cost records retain the certificate choice. Older bundles replay
        # the verified, fully expanded certificate saved by their producer.
        saved_certificate = history.get("gain_selection", {}).get("source") in (
            None,
            "saved_certificate",
        )
        source_request = (
            request["effective"] if saved_certificate else request["original"]
        )
        fresh = _analyze_cost(source_request, limits=limits, diagonal_ids=diagonal_ids)
        if saved_certificate and "gain_selection" in fresh:
            fresh["gain_selection"] = {"source": "saved_certificate", "outcome": "pass"}
    else:
        fresh = _analyze_windows(
            request["effective"], limits=limits, diagonal_ids=diagonal_ids
        )
    fresh["artifact_role"] = "recipient_revalidation"
    fresh["original_request"] = request["original"]
    complete = (
        fresh["execution"]["state"] == "completed"
        and fresh["decision"] != "numerical_unresolved"
    )

    def science(result):
        selected = _scientific_result(result)
        if "gain_selection" in history:
            selected["gain_selection"] = result.get("gain_selection")
        return selected

    old_science, new_science = science(history), science(fresh)

    def numerical_view(value):
        if isinstance(value, dict):
            # Derived numerical arrays carry bitwise digests separately; compare
            # their values under the saved arithmetic contract for semantic replay.
            skip = {
                "derived_digest",
                "derived_state",
                "repair_applied",
                "perturbation_trace_norm_half",
                "original_digest",
                "digests",
            }
            if "input_diagnostics" in value:
                skip.add("state_digest")
            if value.get("kind") == "density_numeric":
                skip.add("content_digest")
            return {k: numerical_view(v) for k, v in value.items() if k not in skip}
        if isinstance(value, list):
            return [numerical_view(v) for v in value]
        return value

    matches = _close(numerical_view(old_science), numerical_view(new_science))
    comparison = {}
    old_window = history.get("windows") if nested else history
    new_window = fresh.get("windows") if nested else fresh
    if all(
        isinstance(w, dict) and w.get("kind") == "window_analysis"
        for w in (old_window, new_window)
    ):
        revision = old_window.get("diagonal_calculator_revision", 10)
        current = new_window["diagonal_calculator_revision"]
        matches = matches and diagonal_readings_match(
            old_window, new_window, diagonal_ids
        )
        if revision != current:
            comparison = {
                "calculator_revision": revision,
                "current_calculator_revision": current,
                "current_result_matches_archive": matches if complete else None,
            }
            # Older windows have no revision field. Replay their original
            # arithmetic without replacing the recipient's corrected result.
            try:
                previous = _analyze_windows(
                    new_window["effective_request"], limits=limits, revision=revision
                )
            except (ValueError, ArithmeticError):
                matches = False
            else:
                # Keep the independent cost replay in the comparison.
                new_science = science(
                    {**fresh, "windows": previous} if nested else previous
                )
                matches = _close(
                    numerical_view(old_science), numerical_view(new_science)
                )
                matches = matches and diagonal_readings_match(
                    old_window, previous, diagonal_ids
                )
    if not complete and not matches:
        matches = None
    same_version = history["producer"]["version"] == __version__
    return {
        "schema": "rcc-refcert.bundle-verification",
        "schema_version": 2,
        "kind": manifest["kind"],
        "producer": producer(),
        **(
            {"manifest_producer": inspection["manifest_producer"]}
            if "manifest_producer" in inspection
            else {}
        ),
        "record_consistency": "pass",
        "fresh_verification": {
            "outcome": "pass" if complete else "inconclusive",
            "evidence": fresh["evidence"],
        },
        "historical_results_supported": matches,
        **comparison,
        "same_version_replay": {
            "status": "different_producer_version"
            if not same_version
            else "match"
            if old_science == new_science
            else "mismatch"
            if complete
            else "inconclusive",
            "producer_version_matches": same_version,
        },
        "historical_result": history,
        "fresh_result": fresh,
        "scope": "Independent computation from the complete saved recipe and target; author history is retained.",
    }


def save_effect_bundle(path, request, result, *, overwrite=False):
    """Save a raw two-arm request and the independently replayable historical record."""
    from ..bounds.api import replay_record
    from ..bounds.contracts import json_ready
    from ..bounds.effects import RECORD, validate_effect_record

    if not isinstance(result, dict) or result.get("schema") != RECORD:
        raise InputError(
            "--bundle on bound counts requires a fixed-effect counts request"
        )
    raw = json_ready(request)
    validate_effect_record(result, raw)
    replay_record(result)
    return _write_json_bundle(
        path,
        raw,
        result,
        version=3,
        kind="fixed_effect_counts",
        request_digest=digest(raw),
        author=result["producer"],
        overwrite=overwrite,
    )


def _read_effect_bundle(path):
    from ..bounds.effects import validate_effect_record

    manifest, raw, history = _read_workflow(path, version=3)
    if not isinstance(history, dict) or not isinstance(raw, dict):
        raise BundleFormatError("expected fixed-effect request and history objects")
    if manifest["producer"] != history.get("producer"):
        raise BundleFormatError("fixed-effect producer identity mismatch")
    validate_effect_record(history, raw)
    return manifest, raw, history


def inspect_effect_bundle(path):
    manifest, _, history = _read_effect_bundle(path)
    return {
        "schema": "rcc-refcert.bundle-inspection",
        "schema_version": 3,
        "kind": manifest["kind"],
        "producer": manifest["producer"],
        "record_consistency": "pass",
        "physical_revalidation": "not_run",
        "historical_decision": history["decision"],
        "request_digest": manifest["request_digest"],
        "request_count": 1,
    }


def verify_effect_bundle(path, *, tol=None):
    from ..bounds.contracts import canonical_hash
    from ..bounds.effects import analyze_effect_counts

    if tol is not None:
        raise InputError(
            "fixed-effect verification uses the saved exact scalar and sampling policy"
        )
    manifest, raw, history = _read_effect_bundle(path)
    fresh = analyze_effect_counts(raw)
    same_version = fresh["producer"] == history["producer"]
    matches = canonical_hash(
        {k: v for k, v in history.items() if k != "producer"}
    ) == canonical_hash({k: v for k, v in fresh.items() if k != "producer"})
    complete = fresh["analysis_state"] == "complete"
    return {
        "schema": "rcc-refcert.bundle-verification",
        "schema_version": 3,
        "kind": manifest["kind"],
        "producer": fresh["producer"],
        "record_consistency": "pass",
        "fresh_verification": {
            "outcome": "pass" if complete else "inconclusive",
            "scope": "recomputed responses, common coverage and RCC conclusions from saved raw inputs",
        },
        "historical_results_supported": matches if complete else None,
        "same_version_replay": {
            "status": "different_producer_version"
            if not same_version
            else "match"
            if matches
            else "mismatch",
            "producer_version_matches": same_version,
        },
        "historical_result": history,
        "fresh_result": fresh,
        "external_premises_verified": False,
    }


def _read_measurement_bundle(path, version):
    from ..bounds.contracts import canonical_hash

    if version == 5:
        from .studies import KIND, RECORD, REQUEST
    else:
        from .pvm import KIND, RECORD, REQUEST

    manifest, raw, history = _read_workflow(path, version=version)
    if (
        not isinstance(raw, dict)
        or raw.get("schema") != REQUEST
        or not isinstance(history, dict)
    ):
        raise BundleFormatError("invalid finite-measurement documents")
    if (
        history.get("schema") != RECORD
        or history.get("kind") != KIND
        or history.get("run_id")
        != (digest(raw) if version == 5 else canonical_hash(raw))
        or history.get("producer") != manifest["producer"]
    ):
        raise BundleFormatError("historical measurement input identity mismatch")
    if version == 5:
        from .studies import source_bindings

        if type(history.get("schema_version")) is not int or history[
            "schema_version"
        ] not in (1, 2):
            raise BundleFormatError("unsupported finite-study result version")
        if history.get("sources") != source_bindings(raw["acquisitions"]):
            raise BundleFormatError("study historical acquisition bindings differ")
        return manifest, raw, history
    saved = history.get("batches")
    if (
        not isinstance(saved, list)
        or not isinstance(raw.get("batches"), list)
        or len(saved) != len(raw["batches"])
    ):
        raise BundleFormatError("PVM acquisition count mismatch")
    from .pvm import prepare_pvm_protocol

    for entry, batch in zip(raw["batches"], saved):
        if (
            not isinstance(entry, dict)
            or not isinstance(batch, dict)
            or "protocol" not in entry
            or "data" not in entry
            or batch.get("protocol_sha256")
            != prepare_pvm_protocol(entry["protocol"])["protocol_sha256"]
            or batch.get("data_sha256") != canonical_hash(entry["data"])
        ):
            raise BundleFormatError(
                "PVM historical evidence bindings differ from the archived acquisitions"
            )
    return manifest, raw, history


def save_measurement_bundle(path, request, result, *, overwrite=False):
    from ..bounds.contracts import canonical_hash, json_ready

    version = 5 if request.get("schema") == "rcc-refcert.finite-study" else 4
    if version == 5:
        from .studies import KIND
        from .studies import analyze_study as analyze
    else:
        from .pvm import KIND
        from .pvm import analyze_pvm_windows as analyze
    raw = json_value(request) if version == 5 else json_ready(request)
    if version == 5 and result.get("schema_version") == 1:
        from .studies import _analyze_study

        fresh = _analyze_study(
            raw, limits=result.get("computation_limits"), record_version=1
        )
    else:
        fresh = analyze(raw, limits=result.get("computation_limits"))
    # Optional plot delivery belongs to the caller, independently of the scientific record.
    history = {k: v for k, v in result.items() if k not in ("execution", "delivery")}
    if canonical_hash(history) != canonical_hash(fresh):
        raise InputError(
            "saved measurement conclusions do not reproduce from the submitted counts"
        )
    return _write_json_bundle(
        path,
        raw,
        history,
        version=version,
        kind=KIND,
        request_digest=digest(raw),
        author=history["producer"],
        overwrite=overwrite,
    )


def inspect_measurement_bundle(path, version):
    m, _, h = _read_measurement_bundle(path, version)
    return {
        "schema": "rcc-refcert.bundle-inspection",
        "schema_version": version,
        "kind": m["kind"],
        "producer": m["producer"],
        "record_consistency": "input_bindings_pass",
        "physical_revalidation": "not_run",
        "historical_decision": h["decision"],
        "request_digest": m["request_digest"],
        "request_count": 1,
    }


def _limited_cooling_replay(history, fresh, recorded):
    """Compare the independently replayed portion of a v2 cooling archive."""
    from ..bounds.contracts import canonical_hash
    from .study_cooling import cycle_prefixes

    base = fresh["model_request"]["candidates"][:2]
    prefixes = list(cycle_prefixes(fresh["parameters"]["cycles"], base, recorded))
    expected = {p["id"] for p in base} | {
        f"cycle-prefix-{i}" for i in range(len(prefixes))
    }
    checked = fresh["candidates"]
    if len(checked) >= len(expected):
        return None

    old_cost = history.get("model_cost", {})
    cost = fresh["model_cost"]
    old_interval = (
        old_cost.get("interval_slots") if isinstance(old_cost, dict) else None
    )
    valid = (
        isinstance(old_interval, list)
        and len(old_interval) == 2
        and all(type(x) is int and x >= 0 for x in old_interval)
        and old_interval[0] <= old_interval[1]
        and old_interval
        == [old_cost.get("lower_bound_slots"), old_cost.get("upper_bound_slots")]
        and old_cost.get("task_core_digest") == cost["task_core_digest"]
    )
    interval_supported = None
    if valid:
        lo, hi = cost["interval_slots"]
        if old_interval[0] <= lo <= hi <= old_interval[1]:
            interval_supported = True
        elif hi < old_interval[0] or lo > old_interval[1]:
            interval_supported = False

    def replayed_fields(record):
        return {
            k: v
            for k, v in record.items()
            if k
            not in {
                "model_request",
                "candidates",
                "model_cost",
                "producer",
                "computation_limits",
            }
        }

    saved = history.get("candidates")
    old_request = history.get("model_request")
    programs = fresh["model_request"]["candidates"]
    same_request = (
        isinstance(old_request, dict)
        and isinstance(old_request.get("candidates"), list)
        and len(old_request["candidates"]) == len(expected)
        and (
            canonical_hash(
                {
                    **old_request,
                    "candidates": old_request["candidates"][: len(programs)],
                }
            )
            == canonical_hash(fresh["model_request"])
        )
    )
    consistent = (
        valid
        and old_cost["lower_bound_slots"] == cost["lower_bound_slots"]
        and old_cost.get("lower_route") == cost["lower_route"]
        and old_cost.get("epsilon_exact") == cost["epsilon_exact"]
        and same_request
        and isinstance(saved, dict)
        and set(saved) == expected
        and canonical_hash({k: saved[k] for k in checked}) == canonical_hash(checked)
        and canonical_hash(replayed_fields(history))
        == canonical_hash(replayed_fields(fresh))
    )
    return {
        "checked": len(checked),
        "expected": len(expected),
        "historical_interval_supported": interval_supported,
        "replayed_fields_consistent": consistent,
    }


def verify_measurement_bundle(path, version, *, limits=None, tol=None):
    from ..bounds.contracts import canonical_hash

    if version == 5:
        from .studies import analyze_study as analyze
    else:
        from .pvm import analyze_pvm_windows as analyze
    if tol is not None:
        raise InputError(
            "measurement verification uses the archived statistical and exact arithmetic policy"
        )
    m, raw, history = _read_measurement_bundle(path, version)
    recorded = WorkflowLimits.from_value(history.get("computation_limits"))
    verification_limits = recorded.restricted_by(limits)
    fresh = analyze(raw, limits=verification_limits)
    replay = fresh
    if version == 5 and history["schema_version"] == 1:
        from .studies import _analyze_study

        # Recompute the original candidate set as well as the current bounds.
        replay = _analyze_study(raw, limits=verification_limits, record_version=1)
    same = fresh["producer"] == history["producer"]
    metadata = {"producer", "computation_limits"}
    matches = canonical_hash(
        {k: v for k, v in replay.items() if k not in metadata}
    ) == canonical_hash({k: v for k, v in history.items() if k not in metadata})
    complete = fresh["analysis_state"] == "complete"
    supported = matches if complete else None
    replay_status = "match" if matches else "mismatch" if complete else "inconclusive"
    coverage = None
    if (
        version == 5
        and history["schema_version"] == 2
        and fresh["decision"] == "cooling"
        and fresh["parameters"]["cycles"] >= 2
        and verification_limits != recorded
        and complete
    ):
        coverage = _limited_cooling_replay(history, fresh, recorded)
        if coverage:
            contradicted = (
                not coverage["replayed_fields_consistent"]
                or coverage["historical_interval_supported"] is False
            )
            supported = False if contradicted else None
            replay_status = "mismatch" if contradicted else "inconclusive"
    return {
        "schema": "rcc-refcert.bundle-verification",
        "schema_version": version,
        "kind": m["kind"],
        "producer": fresh["producer"],
        "record_consistency": "input_bindings_pass",
        "fresh_verification": {
            "outcome": "pass" if complete else "inconclusive",
            "scope": (
                "Recomputed polarization and classical correlation bounds from the archived counts. "
                "Evaluated preparation costs from the declared model and candidate programs."
                if version == 5 and fresh["decision"] == "cooling"
                else "Recomputed joint coverage and finite-window bounds from the archived counts. "
                "Process bounds use the measurement evidence and the applicable model qualifications."
            ),
        },
        "historical_results_supported": supported,
        **({"candidate_replay": coverage} if coverage else {}),
        "same_version_replay": {
            "status": "different_producer_version" if not same else replay_status,
            "producer_version_matches": same,
        },
        "historical_result": history,
        "fresh_result": fresh,
        "external_premises_verified": False,
    }
