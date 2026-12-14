"""Terminal-state RCC lower bounds for the declared model, with D.6 audit records."""

from __future__ import annotations

from fractions import Fraction

from .._version import __version__
from . import task_observations
from .contracts import (
    COUNT_ORIGIN_LABELS,
    Task,
    canonical_hash,
    json_ready,
    keys,
    text,
    validate_projector_hits,
    validate_protocol,
)
from .effects import RECORD, REQUEST, analyze_effect_counts, render_effect_record
from .information import hoeffding_lower, projection_information, spectral_information
from .scalar import (
    InputError,
    Interval,
    bit_text,
    ceil_fraction,
    decimal_string,
    invert_canonical,
    log2_interval,
    probability_text,
    rational,
    require_int,
)


def _cost_terms(task: Task, information: Interval, details: dict, path: str):
    """Shared conservative cost inversion for original and derived records."""
    g = log2_interval(Fraction(task.gamma_classes))
    beta = Interval.point(task.gamma_bits) + log2_interval(task.reference_constant)
    y = information - beta
    inverse, numerical_status = invert_canonical(y, g, task.a)
    if inverse.lower > 0:
        zero_reason = None
    elif path == "spectrum" and information.upper == 0:
        zero_reason = "smoothing_saturated"
    elif details.get("acceptance_margin_exhausted"):
        zero_reason = "sampling_margin_exhausted"
    elif information.upper <= 0:
        zero_reason = "reference_contrast_not_resolved"
    elif y.upper <= 0:
        zero_reason = "model_overhead_exhausted"
    else:
        zero_reason = "numerical_resolution_limited"
    return g, beta, inverse, numerical_status, zero_reason


def _record(
    task: Task,
    information: Interval,
    details: dict,
    path: str,
    inputs: dict,
    statistics: dict | None = None,
) -> dict:
    g, beta, inverse, numerical_status, zero_reason = _cost_terms(
        task, information, details, path
    )
    details = {**details, "one_shot_readout_st_R": (information / g).strings()}
    decl = task.declaration
    record = {
        "schema": "rcc-refcert.bound-record",
        "schema_version": 2,
        "producer": {"name": "rcc-refcert", "version": __version__},
        "artifact_role": "fresh-run-bound",
        "analysis_state": "complete" if numerical_status == "complete" else "partial",
        "record_role": "conditional_cost_lower_bound",
        "task": {"fingerprint": task.fingerprint, **decl["target"]},
        "model": decl["model"],
        "qualification": decl["model"]["qualification"],
        "path": {
            "name": path,
            "cost_formula": "C.4",
            "information_formula": "C.10" if path == "spectrum" else "D.17/C.18",
        },
        "parameters": {
            "dimension": task.dimension,
            "generation_epsilon": str(task.epsilon),
            "program_radius": str(task.epsilon),
            "smoothing_radius": str(task.epsilon),
            "bandwidth_bits_per_slot": g.strings(),
            "beta_bits": beta.strings(),
            "reporting_unit": {
                "symbol": "st_R",
                "bits_per_unit": g.strings(),
                "meaning": "calibrated information unit; full process bound additionally uses beta and cost inversion",
            },
        },
        "calibration": {
            "statistical": statistics,
            "deterministic": {
                "arithmetic": "fraction-endpoints-and-decimal-ln-enclosures",
                "decimal_precision": 64,
                "input_semantics": "exact_as_declared",
                "matrix_eigensolver_certified": False,
            },
        },
        "reference_treatment": {
            "mode": "ideal_support",
            "reference_id": decl["model"]["reference_id"],
        },
        "confidence": None
        if statistics is None
        else {
            "coverage_at_least_exact": str(1 - rational(statistics["delta_stat"])),
            "scope": "sampling_event_under_declared_fixed_n_iid_model; not probability that model premises are true",
        },
        "information": details,
        "cost": {
            "lower_bound_slots": decimal_string(inverse.lower),
            "calculator_enclosure_slots": inverse.strings(),
            "integer_lower_bound_slots": ceil_fraction(inverse.lower)
            if task.integer_cost
            else None,
            "enclosure_upper_is_process_upper_bound": False,
            "numerical_status": numerical_status,
            "zero_reason": zero_reason,
        },
        "flags": [
            "model_premises_external_not_machine_verified",
            "no_general_reachability_or_optimality_inference",
        ],
        "display": {
            "lower_bound_slots": decimal_string(inverse.lower, 8),
            "information_lower_bits": decimal_string(information.lower, 8),
            "rounding": "toward_negative_infinity",
        },
        "provenance": {
            "input_sha256": canonical_hash(inputs),
            "input_snapshot": json_ready(inputs),
            "input_hash_semantics": "submitted-exact-values; spellings may differ",
            "method_reference": "RCC manuscript: Appendices A, C and D; docs/TERMINAL_BOUNDS.md",
        },
    }
    # Check serialization relationships, not the truth of external premises.
    from .records import validate_record

    validate_record(record)
    return record


def bound_from_spectrum(request: dict) -> dict:
    """Compute a terminal lower-bound record from an exact target spectrum and declared task."""
    keys(request, {"task", "spectrum"}, "spectrum request")
    task = Task.from_dict(request["task"])
    info = spectral_information(request["spectrum"], task.dimension, task.epsilon)
    return _record(task, info.information, info.as_dict(), "spectrum", request)


def bound_from_counts(request: dict, *, defs_dir=None, base_dir=None) -> dict:
    """Analyze final-state counts under the supplied protocol.

    Check the returned quantity, evidence layer and analysis state before
    interpreting a task result as a preparation-cost bound.
    """
    if isinstance(request, dict) and request.get("schema") == task_observations.REQUEST:
        from ..workflows.task_definitions import prepare_task_request

        closed = prepare_task_request(request, defs_dir=defs_dir, base_dir=base_dir)
        return task_observations.analyze_task_observations(closed)
    if defs_dir is not None or base_dir is not None:
        raise InputError("definition paths require a task-observation request")
    if isinstance(request, dict) and request.get("schema") == REQUEST:
        return analyze_effect_counts(request)
    keys(request, {"task", "protocol", "data"}, "counts request")
    task = Task.from_dict(request["task"])
    p = validate_protocol(task, request["protocol"])
    n, rank = p["samples"], p["rank"]
    delta = rational(p["delta_stat"], "protocol.delta_stat")
    data = keys(
        request["data"],
        {"protocol_id", "protocol_sha256", "samples", "hits", "origin", "dataset_id"},
        "data",
    )
    if data["protocol_sha256"] != canonical_hash(p):
        raise InputError(
            "missing or mismatched protocol digest. Use the witness and confidence budget frozen before acquisition"
        )
    if data["protocol_id"] != p["id"] or data["samples"] != n:
        raise InputError(
            "counts must match the declared protocol and fixed sample size"
        )
    require_int(data["samples"], "data.samples", 1)
    text(data["dataset_id"], "data.dataset_id")
    if not isinstance(data["origin"], str) or data["origin"] not in {
        "synthetic_fixture",
        "observed_counts",
        "simulation",
    }:
        raise InputError("data origin must be explicit")
    hits = validate_projector_hits(data["hits"], p, task.dimension)
    occupancy = hoeffding_lower(hits, n, delta)
    info = projection_information(occupancy.lower, rank, task.dimension, task.epsilon)
    details = {
        "kind": "fixed_projector_counts",
        "information_semantics": "enclosure_of_witness_lower_bound_only; not upper bound on true Dmax",
        "information_bits": info.strings(),
        "occupancy_endpoint_enclosure": occupancy.strings(),
        "occupancy_lower_used": decimal_string(occupancy.lower),
        "rank": rank,
        "reference_response_exact": str(Fraction(rank, task.dimension)),
        "samples": n,
        "hits": data["hits"],
        "witness_id": p["witness_id"],
        "dataset_id": data["dataset_id"],
        "data_origin": data["origin"],
        "acquisition_protocol_sha256": data["protocol_sha256"],
        "acceptance_margin_exhausted": occupancy.lower <= task.epsilon,
    }
    stat = {
        "event_id": p["id"] + ":occupancy-lower",
        "delta_stat": str(delta),
        "method": "one-sided Hoeffding, D.5",
        "protocol": p,
        "protocol_sha256": canonical_hash(p),
        "chronology_or_iid_independently_verified": False,
    }
    return _record(task, info, details, "fixed_projector_counts", request, stat)


ZERO_EXPLANATIONS = {
    "smoothing_saturated": "The declared tolerance already includes the reference state.",
    "sampling_margin_exhausted": "The occupancy lower endpoint is at or below the generation tolerance.",
    "reference_contrast_not_resolved": "The adjusted target lower bound does not exceed the reference bound. These bounds alone establish no positive contrast.",
    "model_overhead_exhausted": "The one-shot input is fully absorbed by the model overhead.",
    "numerical_resolution_limited": "The current numerical precision resolves a lower bound of zero.",
}


def _enclosure_text(enclosure):
    from decimal import ROUND_CEILING

    lower = decimal_string(Fraction(enclosure["lower"]), 8)
    upper = decimal_string(Fraction(enclosure["upper"]), 8, ROUND_CEILING)
    return lower if lower == upper else f"[{lower}, {upper}]"


def _scale_line(classes, bandwidth):
    return (
        f"Calibration: Gamma_R = {classes} atomic action classes, "
        f"g_R = log2(Gamma_R) = {bit_text(_enclosure_text(bandwidth))} per atomic slot. "
        "One R-structon (st_R) represents g_R bits."
    )


def render_record(
    result: dict,
    *,
    details: bool = False,
    origin=None,
    request=None,
    defs_dir=None,
    base_dir=None,
) -> str:
    """Render a result. To include task evidence, supply its request and the original definition paths."""
    if result.get("schema") == task_observations.RESULT:
        from .measurement_evidence import report_sources

        if request is not None:
            from ..workflows.task_definitions import prepare_task_request

            request = prepare_task_request(
                request, defs_dir=defs_dir, base_dir=base_dir
            )
            if canonical_hash(request) != result.get("request_sha256"):
                raise InputError(
                    "The request does not match the recorded result (request_sha256). "
                    "Use the request from the same calculation or verify its analysis bundle."
                )
            if request.get("acquisition"):
                origin = request["acquisition"]["origin"]
        return task_observations.render_task_observations(
            result, details=details, origin=origin, sources=report_sources(request)
        )
    if result.get("schema") == RECORD:
        return render_effect_record(result, details=details)
    c = result["cost"]
    display = result["display"]
    lines = [
        "RCC lower bound on quantum circuit complexity",
        f"Task: {result['task']['id']} | model: {result['model']['id']}",
        f"Every preparation reaching the target within tolerance in this model costs at least {display['lower_bound_slots']} atomic slots (rounded down).",
    ]
    info = result["information"]
    if c["integer_lower_bound_slots"] is not None:
        lines.append(f"Integer-slot lower bound: {c['integer_lower_bound_slots']}")
    if result["confidence"]:
        lines.append(
            "Sampling coverage is at least "
            + probability_text(result["confidence"]["coverage_at_least_exact"])
            + "."
        )
        lines.append("Data source: " + COUNT_ORIGIN_LABELS[info["data_origin"]])
    lines.append(
        f"One-shot information input: {bit_text(display['information_lower_bits'])} (rounded down)"
    )
    params = result["parameters"]
    lines.append(
        "One-shot RCC readout >= "
        + decimal_string(Fraction(info["one_shot_readout_st_R"]["lower"]), 8)
        + " st_R."
    )
    lines.append(
        _scale_line(
            result["model"]["atomic_action_classes"], params["bandwidth_bits_per_slot"]
        )
    )
    if result["path"]["name"] == "spectrum":
        lines.append(
            f"Mean relative information D = {bit_text(_enclosure_text(info['relative_entropy_bits']))}, "
            f"plus spectral skew = {bit_text(_enclosure_text(info['spectral_skew_bits']))}, "
            f"minus smoothing loss = {bit_text(_enclosure_text(info['smoothing_loss_bits']))}."
        )
        d = info["relative_entropy_bits"]
        g = params["bandwidth_bits_per_slot"]
        main = Interval(Fraction(d["lower"]), Fraction(d["upper"])) / Interval(
            Fraction(g["lower"]), Fraction(g["upper"])
        )
        lines.append(
            f"State-side main term C_R = D/g_R = {_enclosure_text(main.strings())} st_R."
        )
    lines.append(
        f"Generation tolerance: {result['parameters']['generation_epsilon']} (trace distance)"
    )
    lines.append(f"Calculation: {result['analysis_state']}")
    if c["zero_reason"]:
        lines.append("Zero-bound explanation: " + ZERO_EXPLANATIONS[c["zero_reason"]])
    if details:
        import json

        lines.extend(
            [
                "",
                "Detailed record:",
                json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False),
            ]
        )
    return "\n".join(lines) + "\n"


def replay_record(record: dict) -> dict:
    """Recompute a saved scalar record from its exact input snapshot.

    A match confirms that the saved inputs reproduce the recorded calculation.
    """
    from .records import validate_record

    validate_record(record)
    fixed_effect = record["schema"] == RECORD
    if fixed_effect:
        compute = analyze_effect_counts
    elif record["path"]["name"] == "spectrum":
        compute = bound_from_spectrum
    else:
        compute = bound_from_counts
    expected = compute(record["provenance"]["input_snapshot"])
    producer = record.get("producer")
    if not isinstance(producer, dict) or not isinstance(producer.get("version"), str):
        raise InputError("invalid bound record producer")
    release = producer["version"]
    cross_release = release != __version__
    if cross_release and release in {"0.1.3", "0.2.0", "0.3.0", "0.4.0"}:
        # Only the release stamp is allowed to differ. Both inputs and all
        # calculated fields must agree, including their exact JSON types.
        expected["producer"] = {**expected["producer"], "version": release}
    if canonical_hash(expected) != canonical_hash(record):
        raise InputError(
            "saved record differs from the result recomputed from its inputs"
        )
    receipt = {
        "schema": "rcc-refcert.replay",
        "schema_version": 3 if fixed_effect else 2,
        "matches": True,
        "input_sha256": record["provenance"]["input_sha256"],
    }
    if cross_release:
        receipt.update(
            producer_version=release,
            receiver_version=__version__,
            scope="cross-release scientific replay; external premises not verified",
        )
    elif not fixed_effect:
        receipt["scope"] = (
            "same-version computation replay; external premises not verified"
        )
    return receipt
