"""Finite-sample classical binary assignment calibration for a fixed reset budget."""

from fractions import Fraction
from functools import lru_cache

from .binomial import CP_MAX_N, clopper_pearson_lower, clopper_pearson_upper
from .contracts import COUNT_ORIGIN_LABELS, canonical_hash, keys, text
from .effects import probability
from .scalar import (
    BudgetError,
    InputError,
    Interval,
    decimal_string,
    probability_text,
    rational,
    require_int,
)
from .task_observations import REQUEST, RESULT, reset_factor

METHOD = "finite_binary_cp_v1"
ROLES = ("target", "reference")
PROBES = ("false_positive", "false_negative")
SERIES = (*ROLES, *PROBES)


def _bool(value, field):
    if type(value) is not bool:
        raise InputError(f"{field}: declare true or false")
    return value


def _interval(iv):
    return {"lower": str(iv.lower), "upper": str(iv.upper)}


def project_binary_box(a, b, q):
    """Project a closed rectangle for (a,b) and interval for q exactly onto p."""
    if any(iv.lower < 0 or iv.upper > 1 for iv in (a, b, q)):
        raise InputError("binary probability intervals must lie inside [0,1]")
    lo, hi = Fraction(0), Fraction(1)
    # For fixed p, the two extremes of q are affine in p. Require overlap
    # with the observed interval. Each constraint has the form slope * p >= gap.
    for slope, gap in (
        (1 - a.upper - b.lower, q.lower - a.upper),
        (a.lower + b.upper - 1, a.lower - q.upper),
    ):
        if slope > 0:
            lo = max(lo, gap / slope)
        elif slope < 0:
            hi = min(hi, gap / slope)
        elif gap > 0:
            return None
    return Interval(lo, hi) if lo <= hi else None


def _common_channel_possible(a, b, target_lower, reference_upper):
    # One endpoint of the *same* channel must reach the target lower bound
    # and the other must reach the reference upper bound, in either orientation.
    return (a.lower <= reference_upper and 1 - b.lower >= target_lower) or (
        1 - b.upper <= reference_upper and a.upper >= target_lower
    )


@lru_cache(maxsize=128)
def _cp(hits, shots, risk, side):
    if side == "lower":
        return clopper_pearson_lower(hits, shots, risk).lower
    return clopper_pearson_upper(hits, shots, risk).upper


def _sampling(data):
    keys(
        data,
        {
            "method",
            "origin",
            "family_id",
            "acquisition_id",
            "fixed_n_iid",
            "planned_shots",
            "risk_per_tail",
        },
        "sampling",
        {"selection_mode", "analysis_timing", "design_source"},
    )
    if data["method"] != METHOD or data["origin"] not in COUNT_ORIGIN_LABELS:
        raise InputError("supply finite_binary_cp_v1 and a supported count origin")
    for field in ("family_id", "acquisition_id"):
        text(data[field], field)
    _bool(data["fixed_n_iid"], "fixed_n_iid")
    mode = data.get("selection_mode", "exploratory")
    timing = data.get("analysis_timing", "retrospective")
    if mode not in ("prespecified", "exploratory") or timing not in (
        "prospective",
        "retrospective",
    ):
        raise InputError("unknown selection mode or analysis timing")
    if mode == "prespecified" or "design_source" in data:
        text(data.get("design_source"), "design_source")
    plan = keys(data["planned_shots"], set(SERIES), "planned_shots")
    for role, n in plan.items():
        if require_int(n, role, 1) > CP_MAX_N:
            raise BudgetError(
                f"Clopper-Pearson supports up to {CP_MAX_N} trials per series"
            )
    risk = rational(data["risk_per_tail"], "risk_per_tail")
    if not 0 < 6 * risk < 1:
        raise InputError("risk_per_tail must be positive with six-tail sum below one")
    return {
        **data,
        "risk_per_tail": str(risk),
        "selection_mode": mode,
        "analysis_timing": timing,
    }


def _calibration(data):
    keys(
        data, {"id", "scope", "known_probes", "common_channel", *PROBES}, "calibration"
    )
    for k in ("id", "scope"):
        text(data[k], f"calibration.{k}")
    for k in ("known_probes", "common_channel"):
        _bool(data[k], k)
    for k in PROBES:
        rec = data[k]
        if rec is None:
            continue
        keys(rec, {"task_id", "hits", "shots"}, k)
        text(rec["task_id"], "probe task_id")
        shots = require_int(rec["shots"], "probe shots", 1)
        if require_int(rec["hits"], "probe errors") > shots:
            raise InputError("probe errors exceed returned shots")
    return data


def _transfer(spec, binding, factor, sum_risk, *, response="corrected_p"):
    if spec is None:
        return None
    keys(
        spec,
        {
            "scope_sha256",
            "layer",
            "kind",
            "target_bias_upper",
            "reference_bias_upper",
            "failure_probability",
            "bias_source",
            "target_source",
            "reference_source",
            "model_source",
        },
        "physical_transfer",
    )
    if (
        spec["layer"] != f"{response}_to_model_response"
        or spec["scope_sha256"] != binding
    ):
        raise InputError(
            f"physical_transfer must match this batch, event, model and {response.replace('_', '-')} layer"
        )
    if spec["kind"] not in ("hypothetical", "external_bound"):
        raise InputError(
            "physical_transfer.kind must be hypothetical or external_bound"
        )
    for k in ("bias_source", "target_source", "reference_source", "model_source"):
        text(spec[k], k)
    dt = probability(spec["target_bias_upper"], "target_bias_upper")
    dr = probability(spec["reference_bias_upper"], "reference_bias_upper")
    failure = probability(spec["failure_probability"], "failure_probability")
    if sum_risk + failure >= 1:
        raise InputError(
            "combined statistical and supplied physical failure risk must be below one"
        )
    return {
        "kind": spec["kind"],
        f"weighted_{response[-1]}_to_model_bias_upper": str(dt + factor * dr),
        "external_failure_probability": str(failure),
        "net_margin": None,
        "joint_coverage_at_least": None,
        "decision": "pending_calibrated_margin"
        if response == "corrected_p"
        else "pending_observed_margin",
    }


def calibrated_observations(request):
    from ..workflows.task_counts import verify_task_observations
    from ..workflows.task_definitions import check_reset_definitions

    keys(
        request,
        {
            "schema",
            "schema_version",
            "observations",
            "budget",
            "sampling",
            "calibration",
        },
        "finite calibration request",
        {"physical_transfer", "measurement_equivalence"},
    )
    if (
        request["schema"] != REQUEST
        or require_int(request["schema_version"], "schema_version") != 4
    ):
        raise InputError("expected a version-4 task observation request")
    budget = keys(
        request["budget"],
        {"width", "target_id", "model", "max_resets", "epsilon"},
        "budget",
        {"reference"},
    )
    width = require_int(budget["width"], "width", 1)
    check_reset_definitions(budget, width)
    target = text(budget["target_id"], "target_id")
    factor = reset_factor(budget["max_resets"], allow_zero=True)
    eps = probability(budget["epsilon"], "epsilon")
    s = _sampling(request["sampling"])
    cal = _calibration(request["calibration"])
    risk = Fraction(s["risk_per_tail"])
    obs = verify_task_observations(request["observations"], allow_missing_arm=True)
    if sum(len(r["bits_lsb_first"]) for r in obs["bit_mapping"]["registers"]) > width:
        raise InputError("measured wires exceed model width")
    ids = set()
    parts = {role: [] for role in SERIES}
    for row in obs["tasks"]:
        tid = text(row["task_id"], "finite calibration requires identified tasks")
        ids.add(tid)
        parts[row["arm"]].append(row)
    for name in PROBES:
        if (probe := cal[name]) is not None:
            if probe["task_id"] in ids:
                raise InputError(f"reused probe or measurement task {probe['task_id']}")
            ids.add(probe["task_id"])
            parts[name].append(probe)
    totals = {
        k: {
            "hits": sum(r["hits"] for r in parts[k]),
            "shots": sum(r["shots"] for r in parts[k]),
        }
        for k in SERIES
    }
    missing = {}
    for k, c in totals.items():
        gap = s["planned_shots"][k] - c["shots"]
        if gap < 0:
            raise InputError(f"{k}: returned shots exceed fixed sample plan")
        if gap:
            missing[k] = gap
    scope = canonical_hash(
        {
            k: request[k]
            for k in (
                "observations",
                "budget",
                "calibration",
                "sampling",
                "measurement_equivalence",
            )
            if k in request
        }
    )
    transfer = _transfer(request.get("physical_transfer"), scope, factor, 6 * risk)
    res = {
        "schema": RESULT,
        "schema_version": 4,
        "request_sha256": canonical_hash(request),
        "analysis_state": "partial" if missing else "complete",
        "quantity": "finite_binary_calibrated_reset_allowance",
        "method": METHOD,
        "target_id": target,
        "max_resets": budget["max_resets"],
        "reference_factor": factor,
        "epsilon": str(eps),
        "count_origin": s["origin"],
        "sampling": s,
        "totals": totals,
        "missing_planned_shots": missing,
        "physical_transfer_scope_sha256": scope,
        "calibration_id": cal["id"],
        "calibration_scope": cal["scope"],
        "known_probes_declared": cal["known_probes"],
        "common_binary_channel_declared": cal["common_channel"],
        "probe_error_intervals": {},
        "observed_q": {},
        "corrected_p": {},
        "coverage_events": {},
        "claim_events": {},
        "corrected_margin_lower": None,
        "observed_margin_lower": None,
        "observed_joint_coverage_at_least": None,
        "calibrated_joint_coverage_at_least": None,
        "fixed_procedure_failure_bound": None,
        "physical_transfer": transfer,
        "conclusion": "incomplete_sample_plan" if missing else "descriptive_only",
        "hardware_cost_certificate_issued": False,
    }
    sufficient = budget["max_resets"] >= width
    if sufficient:
        res["model_budget_status"] = "budget_suffices_for_all_targets"
        if transfer is not None:
            transfer["decision"] = "budget_suffices_for_all_targets"
    if s["selection_mode"] != "prespecified" or not s["fixed_n_iid"]:
        return res

    intervals = {}
    links = {}
    for name in SERIES:
        if name in missing:
            continue
        c = totals[name]
        observed_binding = canonical_hash(
            sorted(parts[name], key=lambda r: r["task_id"])
        )
        tails = (
            ("lower", "upper")
            if name in PROBES
            else (("lower",) if name == "target" else ("upper",))
        )
        ends = {"lower": Fraction(0), "upper": Fraction(1)}
        links[name] = []
        for side in tails:
            ends[side] = _cp(c["hits"], c["shots"], risk, side)
            record = {
                "series": name,
                "side": side,
                "risk": str(risk),
                "data_sha256": observed_binding,
                "method": METHOD,
                "family_id": s["family_id"],
                "analysis_binding_sha256": scope,
            }
            event = canonical_hash(record)
            res["coverage_events"][event] = record
            links[name].append(event)
        iv = intervals[name] = Interval(ends["lower"], ends["upper"])
        dest = "probe_error_intervals" if name in PROBES else "observed_q"
        res[dest][name] = _interval(iv)
    if all(k in intervals for k in ROLES):
        if s["analysis_timing"] == "prospective":
            res["observed_joint_coverage_at_least"] = str(1 - 2 * risk)
        res["observed_margin_lower"] = str(
            intervals["target"].lower - eps - factor * intervals["reference"].upper
        )
    if missing:
        return res
    if not cal["known_probes"] or not cal["common_channel"]:
        res.update(
            analysis_state="partial", conclusion="calibration_transfer_undeclared"
        )
        return res
    a, b = (intervals[k] for k in PROBES)
    q_t, q_r = (intervals[k] for k in ROLES)
    for role in ROLES:
        res["claim_events"][role] = (
            links[role] + links["false_positive"] + links["false_negative"]
        )
    res["fixed_procedure_failure_bound"] = str(6 * risk)
    if not _common_channel_possible(a, b, q_t.lower, q_r.upper):
        res.update(analysis_state="partial", conclusion="incompatible_shared_channel")
        return res
    p_t = project_binary_box(a, b, q_t)
    p_r = project_binary_box(a, b, q_r)
    res["corrected_p"] = {"target": _interval(p_t), "reference": _interval(p_r)}
    margin = p_t.lower - eps - factor * p_r.upper
    res["corrected_margin_lower"] = str(margin)
    if s["analysis_timing"] == "prospective":
        res["calibrated_joint_coverage_at_least"] = str(1 - 6 * risk)
    if p_t == p_r == Interval(Fraction(0), Fraction(1)):
        res["conclusion"] = "ideal_response_unresolved"
    elif margin > 0:
        res["conclusion"] = "positive_corrected_statistical_allowance"
    else:
        res["conclusion"] = "corrected_allowance_nonpositive"
    if transfer is not None:
        net = margin - Fraction(transfer["weighted_p_to_model_bias_upper"])
        transfer["net_margin"] = str(net)
        if sufficient:
            transfer["decision"] = "budget_suffices_for_all_targets"
        elif net <= 0:
            transfer["decision"] = "budget_not_excluded"
        elif (
            s["analysis_timing"] == "retrospective"
            or transfer["kind"] == "hypothetical"
            or s["origin"] != "observed_counts"
        ):
            transfer["decision"] = "positive_conditional_scenario"
        else:
            transfer["decision"] = "budget_excluded_under_supplied_evidence"
            transfer["joint_coverage_at_least"] = str(
                1 - 6 * risk - Fraction(transfer["external_failure_probability"])
            )
    return res


def render_calibrated(result, *, details=False, sources=None):
    from .measurement_evidence import nonexclusion_text, source_lines

    k = result["max_resets"]
    resets = "one paid pure reset" if k == 1 else f"{k} paid pure resets"
    lines = [
        f"Binary readout calibration for {result['target_id']}. Budget: at most {resets} on every preparation path.",
        f"Data: {COUNT_ORIGIN_LABELS[result['count_origin']]}. Calibration: {result['calibration_id']}.",
    ]
    lines.extend(source_lines(sources, details=details, include_counts=False))
    for name, c in result["totals"].items():
        if not c["shots"]:
            lines.append(f"{name.replace('_', ' ').capitalize()}: no shots returned.")
            continue
        label = "probe errors" if name in PROBES else "observed event hits"
        lines.append(
            f"{name.replace('_', ' ').capitalize()}: {c['hits']}/{c['shots']} {label}."
        )
    observed = result["observed_margin_lower"]
    corrected = result["corrected_margin_lower"]
    retrospective = result["sampling"]["analysis_timing"] == "retrospective"
    if observed is not None:
        lines.append(
            f"Margin from observed responses (q): {decimal_string(100 * Fraction(observed), 6)} percentage points."
        )
        coverage = result["observed_joint_coverage_at_least"]
        if coverage is not None:
            lines.append(
                "Under the declared sampling design, joint coverage of the two observed "
                f"response endpoints is at least {probability_text(coverage)}."
            )
    if corrected is not None:
        lines.append(
            f"Margin from corrected responses (p): {decimal_string(100 * Fraction(corrected), 6)} percentage points for the stated probes and shared readout channel."
        )
        coverage = result["calibrated_joint_coverage_at_least"]
        if coverage is not None:
            lines.append(
                "Under the stated sampling and channel assumptions, joint coverage of the "
                f"calibrated response bounds is at least {probability_text(coverage)}."
            )
    if observed is not None and retrospective:
        endpoints = "observed and corrected" if corrected is not None else "observed"
        lines.append(
            f"The analysis is retrospective. Coverage of the {endpoints} response "
            "endpoints is unassigned for this batch."
        )
    if result["conclusion"] == "ideal_response_unresolved":
        lines.append(
            "The corrected target and reference responses each have a marginal interval of [0, 1]."
        )
    elif result["conclusion"] == "calibration_transfer_undeclared":
        lines.append(
            "Corrected responses require known probes and evidence of a common classical assignment channel."
        )
    elif result["conclusion"] == "incompatible_shared_channel":
        lines.append(
            "No single channel in the calibration box can explain both observed intervals."
        )
    for series, count in result["missing_planned_shots"].items():
        label = series.replace("_", "-") + " probe" if series in PROBES else series
        unit = "shot remains" if count == 1 else "shots remain"
        lines.append(f"{count} {label} {unit} in the fixed sample plan.")
    if result["conclusion"] == "descriptive_only":
        lines.append(
            "These counts give the observed event rates. Confidence bounds require an event "
            "chosen before acquisition and a fixed number of independent, identically "
            "distributed shots within each series."
        )
    sufficient = result.get("model_budget_status") == "budget_suffices_for_all_targets"
    if sufficient:
        from .measurement_evidence import sufficient_budget_text

        lines.append(sufficient_budget_text(result))
        if (
            result["corrected_margin_lower"] is not None
            and Fraction(result["corrected_margin_lower"]) > 0
        ):
            lines.append(
                "The positive corrected margin calls for checking the data and transfer assumptions."
            )
    transfer = result["physical_transfer"]
    if transfer and transfer["net_margin"] is not None:
        decisions = {
            "incompatible_model_evidence": "The model evidence is inconsistent. Budget exclusion is suspended.",
            "budget_suffices_for_all_targets": "The margin measures consistency with the model.",
            "positive_conditional_scenario": "The assumed conditions give a positive net margin after readout calibration.",
        }
        from .measurement_evidence import exclusion_text
        from .scalar import signed_margin_text

        decision = transfer["decision"]
        if decision == "budget_excluded_under_supplied_evidence":
            conclusion = exclusion_text(transfer, sources, calibrated=True)
        elif decision == "budget_not_excluded":
            conclusion = nonexclusion_text(corrected, transfer["net_margin"])
        else:
            conclusion = decisions[decision]
        net = signed_margin_text(Fraction(transfer["net_margin"]))
        lines.append(
            f"After subtracting the supplied residual bias bound, the margin is {net} percentage points. "
            + conclusion
        )
        if transfer["joint_coverage_at_least"] is not None:
            lines[-1] += (
                f" Joint coverage for this budget decision is at least {probability_text(transfer['joint_coverage_at_least'])} ({transfer['joint_coverage_at_least']})."
            )
    elif corrected is not None and not sufficient:
        if Fraction(corrected) <= 0:
            lines.append(
                "The corrected margin cannot exclude the budget even with zero residual bias."
            )
        elif retrospective:
            lines.append(
                "For a prospective test, fix the method and tail risks before collecting a new batch."
            )
        else:
            lines.append(
                "To test the budget with these corrected responses, bind the target and reference "
                "to the preparation model and supply an independent bound on their weighted "
                "residual measurement bias strictly below the unrounded margin."
            )
    if transfer:
        from .measurement_evidence import conflict_text, transfer_guidance

        lines.extend(conflict_text(transfer))
        if transfer["decision"] == "positive_conditional_scenario":
            lines.extend(
                transfer_guidance(
                    transfer,
                    origin=result["count_origin"],
                    retrospective=result["sampling"]["analysis_timing"]
                    == "retrospective",
                    calibrated=True,
                )
            )
    if details:
        sections = (
            ("probe_error_intervals", "Probe error"),
            ("observed_q", "Observed response (q)"),
            ("corrected_p", "Corrected response (p)"),
        )
        for key, label in sections:
            for role, interval in result[key].items():
                name = role.replace("_", " ")
                lines.append(
                    f"{label}, {name}: [{interval['lower']}, {interval['upper']}]."
                )
        lines.append(
            f"Physical transfer scope: {result['physical_transfer_scope_sha256']}."
        )
    return "\n".join(lines) + "\n"
