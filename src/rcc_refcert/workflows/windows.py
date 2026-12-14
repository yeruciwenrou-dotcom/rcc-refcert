"""Subsystem RCC complexity with explicit axes, references and resource scales."""

from __future__ import annotations

import csv
import io
import math
import os
import re
import tempfile
import uuid
from fractions import Fraction
from pathlib import Path
from textwrap import fill

import numpy as np

from . import reference_diagonal as diagonal
from .core import (
    InputError,
    WorkflowLimits,
    action_class_count,
    digest,
    exact_text,
    json_value,
    keys,
    text,
)
from .states import StateInput, check_numeric_diagnostics, prepare_numeric_state


def _keep(value, labels):
    if (
        not isinstance(value, list)
        or any(v not in labels for v in value)
        or len(set(value)) != len(value)
    ):
        raise InputError("window.keep: use distinct declared subsystem labels")
    return [label for label in labels if label in value]


def window_configuration(windows, partition, labels):
    if not isinstance(windows, list) or len(windows) > 256:
        raise InputError("windows: supply at most 256 windows")
    normalized = []
    for item in windows:
        keys(item, {"id", "keep"}, name="window")
        normalized.append(
            {"id": text(item["id"], "window.id"), "keep": _keep(item["keep"], labels)}
        )
    if len({w["id"] for w in normalized}) != len(normalized):
        raise InputError("windows: ids must be unique")
    if partition is not None:
        keys(partition, {"left", "right"}, name="partition")
        partition = {k: _keep(partition[k], labels) for k in ("left", "right")}
        if set(partition["left"]) & set(partition["right"]) or set(
            partition["left"] + partition["right"]
        ) != set(labels):
            raise InputError(
                "partition: left and right must be disjoint and cover all subsystems"
            )
    return normalized, partition


def reference_scale(reference, state):
    keys(reference, {"kind", "gamma", "source"}, name="reference")
    if reference["kind"] != "uniform_product_support":
        raise InputError("reference.kind: expected uniform_product_support")
    gamma = action_class_count(reference["gamma"])
    return {
        "kind": reference["kind"],
        "gamma_exact": exact_text(gamma),
        "g_bits": math.log2(gamma),
        "source": text(reference["source"], "reference.source"),
        "dimension": state.dimension,
        "subsystem_dims": list(state.subsystem_dims),
        "subsystem_labels": list(state.subsystem_labels),
    }


def reduced_matrix(matrix, dims, keep):
    """Trace the complement; retained axes keep their original tensor order."""
    dims = list(dims)
    tensor = np.asarray(matrix).reshape(dims + dims)
    for axis in reversed(range(len(dims))):
        if axis not in keep:
            tensor = np.trace(tensor, axis1=axis, axis2=axis + len(dims))
            dims.pop(axis)
    size = math.prod(dims)
    return tensor.reshape(size, size)


def _diagonal_marginal(state, keep):
    dims = state.subsystem_dims
    kept_dims = [dims[i] for i in keep]
    result = [Fraction(0)] * math.prod(kept_dims)
    for index, value in enumerate(state.data):
        digits = [0] * len(dims)
        for axis in reversed(range(len(dims))):
            index, digits[axis] = divmod(index, dims[axis])
        out = 0
        for axis in keep:
            out = out * dims[axis] + digits[axis]
        result[out] += value
    return result


def _quantity(state, matrix, keep, g, weights, revision):
    axes = [i for i, label in enumerate(state.subsystem_labels) if label in keep]
    size = math.prod(state.subsystem_dims[i] for i in axes)
    if state.kind == "diagonal_exact":
        probabilities = _diagonal_marginal(state, axes)
        if revision >= 11:
            entropy = diagonal.rational_entropy(probabilities)
        else:
            entropy = -math.fsum(
                float(p) * (math.log2(p.numerator) - math.log2(p.denominator))
                for p in probabilities
                if p
            )
        spectrum = {"probabilities_exact": [exact_text(p) for p in probabilities]}
    else:
        reduced = reduced_matrix(matrix, state.subsystem_dims, axes)
        eigenvalues = np.linalg.eigvalsh((reduced + reduced.conj().T) / 2)
        tolerance = state.numeric_policy["tolerance"]
        if eigenvalues[0] < -tolerance or abs(float(eigenvalues.sum()) - 1) > tolerance:
            raise InputError("reduced state exceeds its numerical validity tolerance")
        positive = np.maximum(eigenvalues, 0)
        positive /= positive.sum()
        entropy = -math.fsum(float(p) * math.log2(float(p)) for p in positive if p > 0)
        spectrum = {
            "eigenvalues_numeric": eigenvalues.tolist(),
            "entropy_probabilities_numeric": positive.tolist(),
            "roundoff_mass_adjustment": float(np.abs(positive - eigenvalues).sum()),
        }
    if weights is None:
        deficit = math.log2(size) - entropy
    else:
        marginal = diagonal.marginal(weights, state.subsystem_dims, axes)
        deficit = diagonal.compare_weights(marginal, [1] * size, revision=revision)[
            "D_bits"
        ]
        if deficit is None:
            raise InputError("uniform deficit below binary64 resolution")

    return {
        "keep": list(keep),
        "dimension": size,
        "entropy_bits": entropy,
        "entropy_deficit_bits": deficit,
        "rcc_main_term": deficit / g,
        "arithmetic": "binary64_logarithms",
        **spectrum,
    }


def normalize_window_request(request, *, limits=None):
    from .probes import check_probe_identity

    keys(
        request,
        {"schema", "schema_version", "kind", "states", "reference", "windows"},
        {"partition", "limits", "probe"},
        "window request",
    )
    if (
        request["schema"] != "rcc-refcert.workflow-request"
        or type(request["schema_version"]) is not int
        or request["schema_version"] != 1
        or request["kind"] != "window_analysis"
    ):
        raise InputError("window request: unsupported schema or kind")
    original = json_value(request)
    check_probe_identity(request.get("probe"))
    limits = WorkflowLimits.from_value(
        limits if limits is not None else request.get("limits")
    )
    if (
        not isinstance(request["states"], list)
        or not 1 <= len(request["states"]) <= 256
    ):
        raise InputError("states: supply one to 256 complete states")
    states, records = [], []
    for record in request["states"]:
        keys(record, {"id", "state"}, {"step", "action", "slots"}, "state record")
        name = text(record["id"], "state.id")
        for k in ("step", "slots"):
            if k in record and (type(record[k]) is not int or record[k] < 0):
                raise InputError(f"state.{k}: expected a nonnegative integer")
        if record.get("action") is not None:
            text(record["action"], "state.action")
        state = StateInput.from_dict(record["state"], limits=limits)
        if states and (state.subsystem_dims, state.subsystem_labels) != (
            states[0].subsystem_dims,
            states[0].subsystem_labels,
        ):
            raise InputError(
                "states: comparison requires the same dimensions and physical axes"
            )
        states.append(state)
        records.append({**record, "id": name, "state": state.as_dict()})
    if len({r["id"] for r in records}) != len(records):
        raise InputError("states: ids must be unique")
    windows, partition = window_configuration(
        request["windows"], request.get("partition"), states[0].subsystem_labels
    )
    scale = reference_scale(request["reference"], states[0])
    effective = {
        **original,
        "states": records,
        "reference": {
            "kind": scale["kind"],
            "gamma": scale["gamma_exact"],
            "source": scale["source"],
        },
        "windows": windows,
        "partition": partition,
        "limits": limits.as_dict(),
    }
    return original, effective, states, scale, limits


def analyze_windows(request, *, limits=None):
    """Measure global and subsystem RCC for states on the declared reference scale."""
    from .pvm import REQUEST, analyze_pvm_windows
    from .reference_series import REQUEST as SERIES_REQUEST
    from .reference_series import analyze_reference

    if isinstance(request, dict) and request.get("schema") == SERIES_REQUEST:
        return analyze_reference(request, limits=limits)
    if isinstance(request, dict) and request.get("schema") == REQUEST:
        return analyze_pvm_windows(request, limits=limits)

    return _analyze_windows(request, limits=limits)


def _analyze_windows(request, *, limits, revision=diagonal.REVISION, diagonal_ids=None):
    from .api import producer

    original, effective, states, scale, limits = normalize_window_request(
        request, limits=limits
    )
    profiles, remaining = [], limits.max_windows
    unresolved = False
    for record, state in zip(effective["states"], states):
        labels = list(state.subsystem_labels)
        # The global quantity and partition reductions count toward the budget.
        keeps = [labels] + [w["keep"] for w in effective["windows"]]
        if effective["partition"] is not None:
            keeps += list(effective["partition"].values())
        unique = {tuple(k) for k in keeps}
        if len(profiles) >= limits.max_trajectory_states or len(unique) > remaining:
            break
        remaining -= len(unique)
        matrix, diagnostics = (
            (
                None,
                {
                    "outcome": "pass",
                    "policy": "exact_diagonal",
                    "original_digest": state.content_digest,
                },
            )
            if state.kind == "diagonal_exact"
            else prepare_numeric_state(state, limits=limits)
        )
        profile = {k: v for k, v in record.items() if k != "state"}
        profile.update(
            state_digest=state.content_digest,
            input_diagnostics=diagnostics,
            global_quantity=None,
            windows=[],
            partition=None,
        )
        if diagnostics["outcome"] != "pass":
            unresolved = True
            profiles.append(profile)
            continue
        weights = None
        if state.kind == "diagonal_exact":
            weights = state.data
        elif np.count_nonzero(matrix) == np.count_nonzero(matrix.diagonal()):
            from .reference_identity import ExactState

            weights = ExactState(matrix, state.subsystem_dims).diagonal_weights
        if weights is not None and diagonal_ids is not None:
            diagonal_ids.add(record["id"])
        quantities = {
            keep: _quantity(state, matrix, keep, scale["g_bits"], weights, revision)
            for keep in unique
        }
        global_q = quantities[tuple(labels)]
        profile["global_quantity"] = global_q
        profile["windows"] = [
            {"id": w["id"], **quantities[tuple(w["keep"])]}
            for w in effective["windows"]
        ]
        partition = effective["partition"]
        if partition is not None:
            left, right = (quantities[tuple(partition[k])] for k in ("left", "right"))
            information = (
                left["entropy_bits"] + right["entropy_bits"] - global_q["entropy_bits"]
            )
            if weights is not None:
                information = diagonal.partition_information(
                    weights,
                    state.subsystem_dims,
                    [labels.index(v) for v in partition["left"]],
                    [labels.index(v) for v in partition["right"]],
                    revision=revision,
                )
                if information is None:
                    raise InputError("partition information below binary64 resolution")
            profile["partition"] = {
                "left": left,
                "right": right,
                "total_correlation_bits": information,
                "total_correlation_scaled": information / scale["g_bits"],
                "decomposition_residual": global_q["rcc_main_term"]
                - left["rcc_main_term"]
                - right["rcc_main_term"]
                - information / scale["g_bits"],
                "interpretation": "total correlation; for diagonal states this is classical mutual information",
            }
        profiles.append(profile)
    limited = len(profiles) != len(states)
    return {
        "schema": "rcc-refcert.workflow-result",
        "schema_version": 1,
        "kind": "window_analysis",
        "producer": producer(),
        "diagonal_calculator_revision": revision,
        "artifact_role": "author_analysis",
        "run_id": uuid.uuid4().hex,
        "original_request": original,
        "effective_request": effective,
        "digests": {"request": digest(effective)},
        "reference": scale,
        "rcc_main_term_unit": "st_R",
        "execution": {
            "state": "partial" if limited or unresolved else "completed",
            "reason": "resource_limited"
            if limited
            else "numerical_evidence_unresolved"
            if unresolved
            else None,
        },
        "decision": "numerical_unresolved" if unresolved else "window_analysis",
        "evidence": {"windows": "numerical_entropy"},
        "profiles": profiles,
        "diagnostics": {
            "requested_states": len(states),
            "analyzed_states": len(profiles),
            "window_evaluations": limits.max_windows - remaining,
            "comparison_tolerance": 1e-10,
            "entropy_precision": "binary64; no rigorous error enclosure",
        },
    }


def attach_cost_windows(result, *, limits, diagonal_ids=None):
    from ..limits import ResourceLimitError
    from .core import BudgetError

    options = keys(
        result["effective_request"]["windows"],
        {"windows"},
        {"partition", "steps"},
        "cost windows",
    )
    model = result["effective_request"]["model"]
    steps = options.get("steps")
    if steps is not None and (
        not isinstance(steps, list)
        or any(type(s) is not int or s < 0 for s in steps)
        or len(set(steps)) != len(steps)
    ):
        raise InputError("windows.steps: use distinct nonnegative step numbers")
    records = []
    for candidate in result["candidates"]:
        for step in candidate["trajectory"]:
            if steps is None or step["step"] in steps:
                records.append({"id": f"{candidate['id']}:{step['step']}", **step})
    if not records:
        result["windows"] = {
            "status": "unavailable",
            "reason": "no saved legal candidate trajectory",
        }
        return
    window_request = {
        "schema": "rcc-refcert.workflow-request",
        "schema_version": 1,
        "kind": "window_analysis",
        "states": records[:256],
        "reference": model["reference"],
        "windows": options["windows"],
        "partition": options.get("partition"),
        "limits": limits.as_dict(),
    }
    try:
        result["windows"] = _analyze_windows(
            window_request, limits=limits, diagonal_ids=diagonal_ids
        )
        nested = result["windows"]["execution"]
        reason = "resource_limited" if len(records) > 256 else nested["reason"]
        if reason and result["execution"]["state"] == "completed":
            result["execution"] = {
                "state": "partial",
                "reason": f"optional_windows_{reason}",
            }
    except (ResourceLimitError, BudgetError) as exc:
        result["windows"] = {"status": "resource_limited", "reason": str(exc)}
        if result["execution"]["state"] == "completed":
            result["execution"] = {
                "state": "partial",
                "reason": "optional_windows_resource_limited",
            }


def _close(a, b, tolerance=1e-10):
    if isinstance(a, float) and isinstance(b, (int, float)):
        return (
            math.isfinite(a)
            and math.isfinite(b)
            and abs(a - b) <= tolerance * max(1, abs(a), abs(b))
        )
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k], tolerance) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y, tolerance) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def diagonal_readings_match(history, fresh, diagonal_ids):
    """Require relative agreement for nonnegative diagonal readings, including zero."""

    def agrees(old, new, fields):
        return all(
            type(old[k]) is float
            and math.isclose(old[k], new[k], rel_tol=1e-10, abs_tol=0.0)
            for k in fields
        )

    for old, new in zip(history["profiles"], fresh["profiles"]):
        if new["id"] not in diagonal_ids:
            continue
        if old["global_quantity"] is None:
            return False
        pairs = [
            (old["global_quantity"], new["global_quantity"]),
            *zip(old["windows"], new["windows"]),
        ]
        if new["partition"] is not None:
            if old["partition"] is None or not agrees(
                old["partition"],
                new["partition"],
                ("total_correlation_bits", "total_correlation_scaled"),
            ):
                return False
            pairs.extend(
                (old["partition"][k], new["partition"][k]) for k in ("left", "right")
            )
        if any(
            not agrees(x, y, ("entropy_deficit_bits", "rcc_main_term"))
            for x, y in pairs
        ):
            return False
    return True


def check_window_history(history, *, limits):
    revision = history.get("diagonal_calculator_revision", 10)
    if type(revision) is not int or revision not in (10, diagonal.REVISION):
        raise InputError("history: unsupported diagonal calculator revision")
    if history.get("rcc_main_term_unit", "st_R") != "st_R":
        raise InputError("history: expected rcc_main_term_unit to be st_R")
    _, effective, states, scale, _ = normalize_window_request(
        history["effective_request"], limits=limits
    )
    if (
        history["digests"] != {"request": digest(history["effective_request"])}
        or history["reference"] != scale
    ):
        raise InputError("history: window request or reference binding mismatch")
    profiles = history["profiles"]
    unresolved = any(p["input_diagnostics"]["outcome"] != "pass" for p in profiles)
    if history["decision"] != (
        "numerical_unresolved" if unresolved else "window_analysis"
    ):
        raise InputError("history: window decision is inconsistent with its evidence")
    if len(profiles) > len(states) or (
        history["execution"]["state"] == "completed"
        and (len(profiles) != len(states) or unresolved)
    ):
        raise InputError("history: window completion or profile count mismatch")
    for record, state, profile in zip(effective["states"], states, profiles):
        if (
            profile["state_digest"] != state.content_digest
            or profile["id"] != record["id"]
        ):
            raise InputError("history: window state binding mismatch")
        if state.kind == "density_numeric":
            check_numeric_diagnostics(
                state, profile["input_diagnostics"], limits=limits
            )
        elif profile["input_diagnostics"] != {
            "outcome": "pass",
            "policy": "exact_diagonal",
            "original_digest": state.content_digest,
        }:
            raise InputError("history: exact window diagnostics mismatch")
        if profile["input_diagnostics"]["outcome"] != "pass":
            if (
                profile["global_quantity"] is not None
                or profile["windows"]
                or profile["partition"] is not None
                or history["decision"] != "numerical_unresolved"
            ):
                raise InputError("history: unresolved state has asserted window values")
            continue
        if len(profile["windows"]) != len(effective["windows"]):
            raise InputError("history: window count mismatch")
        if profile["global_quantity"]["keep"] != list(state.subsystem_labels):
            raise InputError("history: global quantity must retain every subsystem")
        for saved, expected in zip(profile["windows"], effective["windows"]):
            if saved["id"] != expected["id"] or saved["keep"] != expected["keep"]:
                raise InputError("history: window label or axes mismatch")
        quantities = [profile["global_quantity"], *profile["windows"]]
        partition = profile["partition"]
        if (partition is None) != (effective["partition"] is None):
            raise InputError("history: partition mismatch")
        if partition is not None:
            if any(
                partition[k]["keep"] != effective["partition"][k]
                for k in ("left", "right")
            ):
                raise InputError("history: partition axes mismatch")
            quantities += [partition["left"], partition["right"]]
            information = (
                partition["left"]["entropy_bits"]
                + partition["right"]["entropy_bits"]
                - profile["global_quantity"]["entropy_bits"]
            )
            if not _close(
                information, partition["total_correlation_bits"]
            ) or not _close(
                information / scale["g_bits"], partition["total_correlation_scaled"]
            ):
                raise InputError("history: total correlation is inconsistent")
            residual = (
                profile["global_quantity"]["rcc_main_term"]
                - partition["left"]["rcc_main_term"]
                - partition["right"]["rcc_main_term"]
                - information / scale["g_bits"]
            )
            if not _close(residual, partition["decomposition_residual"]):
                raise InputError("history: partition residual is inconsistent")
        for q in quantities:
            labels = _keep(q["keep"], state.subsystem_labels)
            dimension = math.prod(
                d
                for d, label in zip(state.subsystem_dims, state.subsystem_labels)
                if label in labels
            )
            if (
                dimension != q["dimension"]
                or not -1e-10 <= q["entropy_bits"] <= math.log2(dimension) + 1e-10
            ):
                raise InputError("history: window dimension or entropy range mismatch")
            deficit = math.log2(dimension) - q["entropy_bits"]
            if not _close(deficit, q["entropy_deficit_bits"]) or not _close(
                deficit / scale["g_bits"], q["rcc_main_term"]
            ):
                raise InputError("history: window deficit or scale is inconsistent")


def _window_number(value):
    if value == 0:
        return "0"
    return "~0" if -1e-12 < value < 0 else f"{value:.10g}"


def _window_bits(value):
    number = _window_number(value)
    unit = "bit" if number == "1" else "bits"
    return f"{number} {unit}"


def _window_labels(result):
    """Resolve collisions after adding the generated series, keeping CSV IDs intact."""
    labels = {("global", "global"): "global"}
    settings = result["effective_request"]
    part = settings["partition"]
    if part is not None:
        left, right = (", ".join(part[side]) for side in ("left", "right"))
        name = f"correlation ({left} | {right})"
        labels["partition_correlation", name] = name
    used = set(labels.values())
    for window in settings["windows"]:
        name = window["id"]
        base = " ".join(name.split())
        if base in used and not base.startswith("subsystem: "):
            base = f"subsystem: {base}"
        label = base
        index = 1
        while label in used:
            index += 1
            label = f"{base} [{index}]"
        used.add(label)
        labels["subsystem", name] = label
    return labels


def _profile_note(result):
    requested = len(result["effective_request"]["states"])
    resolved = sum(p["global_quantity"] is not None for p in result["profiles"])
    if resolved == requested:
        return ""
    reasons = []
    if len(result["profiles"]) < requested:
        reasons.append("resource limit reached")
    if resolved < len(result["profiles"]):
        reasons.append("numerical checks unresolved")
    reason = ", ".join(reasons)
    return f"{resolved} of {requested} profiles shown ({reason})"


def window_report_lines(result, *, details=False):
    from .render import _decision_label, _repair_note, density_check_lines

    display = _window_labels(result)
    ref = result["reference"]
    lines = ["RCC subsystem complexity profiles"]
    if note := _profile_note(result):
        lines.append(note)
    if result["decision"] != "window_analysis":
        lines.append(f"Decision: {_decision_label(result['decision'])}")
    lines += [
        (
            f"The reference is uniform on the declared product support. Each atomic slot "
            f"offers Gamma={ref['gamma_exact']} action classes, giving a bandwidth of "
            f"g_R={_window_bits(ref['g_bits'])} per slot."
        ),
        (
            "For each subsystem A, C = [log2(d_A) - S(rho_A)] / g_R is the "
            "entropy deficit relative to the uniform state, expressed in st_R."
        ),
    ]
    records = {record["id"]: record for record in result["effective_request"]["states"]}
    for profile in result["profiles"]:
        lines.append(f"State: {profile['id']}")
        record = records[profile["id"]]
        metadata = f"Step {record['step']}" if "step" in record else ""
        if record.get("action") is not None:
            metadata = (
                f"{metadata}: {record['action']}"
                if metadata
                else f"Action: {record['action']}"
            )
        if "slots" in record:
            unit = "slot" if record["slots"] == 1 else "slots"
            cost = f"cumulative cost {record['slots']} atomic {unit}"
            metadata = f"{metadata}; {cost}" if metadata else cost.capitalize()
        if metadata:
            lines.append(f"  {metadata}")
        if profile["global_quantity"] is None:
            reason, *checks = density_check_lines(profile["input_diagnostics"], details)
            lines.append("  Numerical input checks unresolved: " + reason)
            lines.extend("  " + check for check in checks)
            continue
        diagnostics = profile["input_diagnostics"]
        if diagnostics.get("repair_applied"):
            lines.append(
                "  Profile computed from the repaired state. "
                + _repair_note(diagnostics)
            )
        readings = [("global", profile["global_quantity"])]
        readings.extend((display["subsystem", q["id"]], q) for q in profile["windows"])
        for label, q in readings:
            lines.append(
                f"  {label}: C={_window_number(q['rcc_main_term'])} st_R; entropy={_window_bits(q['entropy_bits'])}; deficit={_window_bits(q['entropy_deficit_bits'])}"
            )
        if profile["partition"] is not None:
            left = ", ".join(profile["partition"]["left"]["keep"])
            right = ", ".join(profile["partition"]["right"]["keep"])
            lines.append(
                f"  Correlation contribution ({left} | {right}): {_window_number(profile['partition']['total_correlation_scaled'])} st_R"
            )
            lines.append(
                f"  Total correlation (mutual information): {_window_bits(profile['partition']['total_correlation_bits'])}"
            )
        if details:
            if diagnostics.get("repair_applied"):
                lines.append(f"  Original state identity: {profile['state_digest']}")
                lines.append(
                    f"  Derived state identity: {diagnostics['derived_digest']}"
                )
            else:
                lines.append(f"  State identity: {profile['state_digest']}")
    lines.append(f"Scale source: {ref['source']}")
    if details:
        lines.append(
            "Entropies use binary64 logarithms. Only values strictly between -1e-12 and zero are shown as ~0. JSON and CSV retain the original values."
        )
    elif any("~0 " in line for line in lines):
        lines.append("Values displayed as ~0 have magnitude below 1e-12.")
    if any(p.get("partition") is not None for p in result["profiles"]):
        lines.append(
            "For mixed states, total correlation can include classical correlations."
        )
    return lines


def export_window_files(result, *, csv_path=None, plot_path=None, overwrite=False):
    """Export global, subsystem and correlation readings or measured-window intervals to CSV and figures."""
    from .cli import validate_output_paths, write_atomic

    if csv_path is not None and plot_path is not None:
        validate_output_paths((), (csv_path, plot_path))
    if result.get("kind") == "reference_analysis":
        from .reference_exports import export_reference_series

        return export_reference_series(result, csv_path, plot_path, overwrite)
    if result.get("kind") == "pvm_windows":
        from .pvm_render import export_pvm

        return export_pvm(result, csv_path, plot_path, overwrite)
    rows = []
    for profile in result["profiles"]:
        state = profile["id"]
        quantities = [("subsystem", q["id"], q) for q in profile["windows"]]
        if profile["global_quantity"] is not None:
            quantities.insert(0, ("global", "global", profile["global_quantity"]))
        for kind, label, q in quantities:
            rows.append(
                {
                    "state": state,
                    "window": label,
                    "entropy_bits": q["entropy_bits"],
                    "deficit_bits": q["entropy_deficit_bits"],
                    "rcc_main_term": q["rcc_main_term"],
                    "kind": kind,
                    "reading_st_R": q["rcc_main_term"],
                }
            )
        partition = profile["partition"]
        if partition is not None:
            left, right = (
                ", ".join(partition[side]["keep"]) for side in ("left", "right")
            )
            rows.append(
                {
                    "state": state,
                    "window": f"correlation ({left} | {right})",
                    "kind": "partition_correlation",
                    "correlation_bits": partition["total_correlation_bits"],
                    "reading_st_R": partition["total_correlation_scaled"],
                }
            )
    if csv_path is not None:
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "state",
                "window",
                "entropy_bits",
                "deficit_bits",
                "rcc_main_term",
                "kind",
                "correlation_bits",
                "reading_st_R",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
        write_atomic(csv_path, stream.getvalue(), overwrite=overwrite)
    if plot_path is None:
        return
    figure = window_figure(result, plot_path, len(rows))
    if figure is None:
        return
    fig, ax = figure
    calibration = rf"$\mathrm{{st}}_R$, $\Gamma_R={result['reference']['gamma_exact']}$"
    profiles = result["profiles"]
    note = _profile_note(result)
    suffix = f"\n{note}" if note else ""
    if not rows:
        ax.set_axis_off()
        reason = result["execution"].get("reason") or "no resolved profiles"
        message = (
            "Resource limit reached"
            if reason == "resource_limited"
            else reason.replace("_", " ")
        )
        ax.text(
            0.5,
            0.5,
            f"No profile values available\n{note or message}",
            ha="center",
            va="center",
            transform=ax.transAxes,
        )
        save_window_figure(fig, plot_path, overwrite)
        return
    display = _window_labels(result)
    groups = {}
    for p in profiles:
        program, sep, step = p["id"].rpartition(":")
        if not sep or "step" not in p or step != str(p["step"]):
            groups = {}
            break
        groups.setdefault(program, {})[p["id"]] = p["step"]
    if 0 < len(groups) <= 4:
        fig.clear()
        fig.set_size_inches(9, 3 * len(groups) + 1.2)
        panels = fig.subplots(len(groups), 1, sharex=True, sharey=True, squeeze=False)
        legend_series = {}
        for (program, states), panel in zip(groups.items(), panels[:, 0]):
            series = {}
            for row in rows:
                if row["state"] in states:
                    series.setdefault((row["kind"], row["window"]), {})[
                        row["state"]
                    ] = row["reading_st_R"]
            for (kind, label), values in series.items():
                (artist,) = panel.plot(
                    list(states.values()),
                    [values.get(state, float("nan")) for state in states],
                    marker="o",
                    markersize=4,
                    linestyle="--" if kind == "partition_correlation" else "-",
                    label=display[kind, label],
                )
                legend_series.setdefault((kind, label), artist)
            panel.set_title(
                fill(program, 55), loc="left", fontsize=10, parse_math=False
            )
            panel.set_axisbelow(True)
            panel.grid(axis="y", color="0.9", linewidth=0.7)
        if legend_series:
            handles = list(legend_series.values())
            legend = fig.legend(
                handles,
                ["series"] * len(handles),
                loc="outside lower center",
                ncols=3,
                frameon=False,
            )
            for label, artist in zip(legend.get_texts(), handles):
                label.set_text(artist.get_label())
                label.set_parse_math(False)
        panels[-1, 0].set_xlabel("Preparation step")
        fig.supylabel(f"State-side RCC contribution ({calibration})")
        fig.suptitle("Subsystem RCC during preparation" + suffix, fontweight="bold")
    else:
        colors = {
            "global": "#233858",
            "subsystem": "#31778a",
            "partition_correlation": "#a25124",
        }
        ax.barh(
            range(len(rows)),
            [r["reading_st_R"] for r in rows],
            color=[colors[r["kind"]] for r in rows],
        )
        labels = []
        for i, row in enumerate(rows):
            name = display[row["kind"], row["window"]]
            labels.append(fill(f"{row['state']} / {name}", 28))
            if row["reading_st_R"] == 0:
                ax.plot(
                    0, i, "o", color=colors[row["kind"]], markersize=4, clip_on=False
                )
                ax.annotate(
                    "0", (0, i), xytext=(6, 0), textcoords="offset points", va="center"
                )
        lines = sum(label.count("\n") + 1 for label in labels)
        fig.set_figheight(max(3, 1 + 0.3 * lines))
        ax.set_yticks(range(len(rows)), labels)
        for label in ax.get_yticklabels():
            label.set_parse_math(False)
        ax.invert_yaxis()
        ax.set_xlabel(f"State-side RCC contribution ({calibration})")
        ax.set_title(
            "Complexity profiles across subsystems" + suffix,
            loc="left",
            fontweight="bold",
        )
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="0.9", linewidth=0.7)
    save_window_figure(fig, plot_path, overwrite)


def validate_plot_path(plot_path):
    if Path(plot_path).suffix.lower() not in {".svg", ".png", ".pdf"}:
        raise InputError("plot: choose .svg, .png or .pdf")


def window_figure(result, plot_path, row_count):
    validate_plot_path(plot_path)
    try:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
    except ImportError:
        result["execution"] = {
            "state": "partial",
            "reason": "optional_plot_dependency_missing",
        }
        return
    if row_count > 128:
        result["execution"] = {"state": "partial", "reason": "optional_plot_row_limit"}
        return
    fig = Figure(figsize=(7.6, max(3, 0.3 * row_count + 1)), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    return fig, ax


# Matplotlib stores glyph outlines in FreeType units (64 per point).
# Some SVG readers lose the scale on a path referenced through <use>.
# Match only the backend's coordinate-only glyph paths, leaving arcs,
# other transforms, embedded text and the rest of the document intact.
_GLYPH_PATH = re.compile(
    rb'(<path id="[^"\n]+" d=")([MLQCZz0-9.,+\s-]+)" transform="scale\(0\.015625\)"(?=\s*/>)'
)
_COORDINATE = re.compile(rb"[-+]?(?:\d+\.?\d*|\.\d+)")


def _inline_glyph_scale(match):
    def scaled(number):
        return str(float(number[0]) / 64).encode("ascii")

    return match[1] + _COORDINATE.sub(scaled, match[2]) + b'"'


def save_window_figure(fig, plot_path, overwrite):
    destination = Path(plot_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=".rcc-plot-", suffix=destination.suffix, dir=destination.parent
    )
    os.close(fd)
    try:
        fig.savefig(temporary)
        if destination.suffix.lower() == ".svg":
            svg = Path(temporary)
            data, count = _GLYPH_PATH.subn(_inline_glyph_scale, svg.read_bytes())
            if count:
                svg.write_bytes(data)
        if overwrite:
            os.replace(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
