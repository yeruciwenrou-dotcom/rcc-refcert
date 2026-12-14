"""Fixed mixtures of task responses under one declared family of tail events."""

from collections import Counter
from decimal import ROUND_CEILING, ROUND_FLOOR
from fractions import Fraction

from .contracts import canonical_hash, keys, text
from .scalar import (
    BudgetError,
    InputError,
    decimal_string,
    probability_text,
    rational,
    require_int,
    response_percent_label,
)
from .task_observations import REQUEST, RESULT, _lower_endpoint

METHOD = "stratified_task_geometric_v1"
TAILS = ("lower", "upper")


def _named(obj, name, limit, *, empty=False):
    if not isinstance(obj, dict) or (not obj and not empty):
        raise InputError(f"{name}: expected a named object")
    if len(obj) > limit:
        raise BudgetError(f"{name}: limit is {limit}")
    for key in obj:
        text(key, name)
    return obj


def _sampling(data):
    keys(
        data,
        {"method", "family_id", "acquisition_id", "independent_fixed_tasks"},
        "sampling",
        {"selection_mode", "analysis_timing", "design_source"},
    )
    if data["method"] != METHOD or type(data["independent_fixed_tasks"]) is not bool:
        raise InputError(
            "declare stratified_task_geometric_v1 and boolean independent_fixed_tasks"
        )
    text(data["family_id"], "family_id")
    text(data["acquisition_id"], "acquisition_id")
    mode = data.get("selection_mode", "exploratory")
    timing = data.get("analysis_timing", "retrospective")
    if mode not in ("exploratory", "prespecified") or timing not in (
        "prospective",
        "retrospective",
    ):
        raise InputError("invalid selection_mode or analysis_timing")
    if mode == "prespecified" or "design_source" in data:
        text(data.get("design_source"), "design_source")
    return {**data, "selection_mode": mode, "analysis_timing": timing}


def _groups(plan, rows, shared):
    observed = {row["task_id"]: row for row in rows}
    groups, ledger, assigned = {}, {}, set()
    for name, spec in _named(plan, "groups", 256).items():
        keys(spec, {"arm", "task_ids"}, "group", {"risks"})
        arm, ids = spec["arm"], spec["task_ids"]
        if arm not in ("reference", "target") or not isinstance(ids, list):
            raise InputError(f"{name}: supply an arm and list of planned task_ids")
        if len(ids) > 4096 or len(assigned) + len(ids) > 8192:
            raise BudgetError("at most 4096 tasks per group and 8192 per family")
        for tid in ids:
            text(tid, "task_id")
            if tid in assigned:
                raise InputError(
                    f"repeated task {tid}: reuse the group in another mixture"
                )
            assigned.add(tid)
        available = [observed[tid] for tid in sorted(ids) if tid in observed]
        for row in available:
            if row["arm"] != arm or row.get("stratum", name) != name:
                raise InputError(
                    f"task {row['task_id']}: arm or stratum disagrees with group {name}"
                )
        rates = [Fraction(row["hits"], row["shots"]) for row in available]
        missing = sorted(set(ids) - observed.keys())
        unknown = Fraction(len(missing), len(ids)) if ids else Fraction(1)
        known = sum(rates, Fraction()) / len(ids) if ids else Fraction()
        rec = {
            "arm": arm,
            "planned_tasks": len(ids),
            "observed_tasks": len(rates),
            "missing_task_ids": missing,
            "missing_weight": str(unknown),
            "known_contribution": str(rational(known, "known contribution")),
            "point": None if unknown else str(known),
            "tail_events": {},
            "lower": None,
            "upper": None,
        }
        risks = keys(spec.get("risks", {}), set(), "group.risks", set(TAILS))
        # Bind the population even when its entire roster is missing.
        binding = canonical_hash(
            {
                "shared": shared,
                "group": name,
                "arm": arm,
                "planned_task_ids": sorted(ids),
                "observed": available,
            }
        )
        for tail, value in risks.items():
            risk = rational(value, "tail risk")
            if not 0 < risk < 1:
                raise InputError("tail risk must lie strictly between zero and one")
            event_id = canonical_hash(
                {"group_binding": binding, "tail": tail, "risk": str(risk)}
            )
            rec["tail_events"][tail] = event_id
            ledger[event_id] = {
                "group": name,
                "tail": tail,
                "risk": str(risk),
                "group_binding": binding,
            }
            if (
                not unknown
                and shared["sampling"]["independent_fixed_tasks"]
                and shared["sampling"]["selection_mode"] == "prespecified"
            ):
                endpoint = (
                    _lower_endpoint(rates, risk)
                    if tail == "lower"
                    else 1 - _lower_endpoint([1 - r for r in rates], risk)
                )
                rec[tail] = str(endpoint)
        groups[name] = rec
    if observed.keys() - assigned:
        raise InputError(
            "observations include tasks outside the declared group rosters"
        )
    return groups, ledger


def _mixture(name, weights, groups):
    weights = {
        k: rational(v, "fixed weight") for k, v in _named(weights, name, 256).items()
    }
    if (
        weights.keys() - groups.keys()
        or min(weights.values()) < 0
        or sum(weights.values()) != 1
    ):
        raise InputError(
            f"{name}: use known groups and nonnegative weights summing exactly to one"
        )
    parts = [(groups[key], w) for key, w in weights.items() if w]
    arms = {g["arm"] for g, _ in parts}
    if len(arms) != 1:
        raise InputError(f"{name}: a mixture must belong to one arm")
    known = sum(w * Fraction(g["known_contribution"]) for g, w in parts)
    unknown = sum(w * Fraction(g["missing_weight"]) for g, w in parts)
    result = {
        "arm": arms.pop(),
        "weights": {k: str(v) for k, v in weights.items()},
        "point": None if unknown else str(rational(known)),
        "missing_weight": str(rational(unknown)),
        "missing_mass_range": [str(rational(known)), str(rational(known + unknown))],
        "tail_events": {},
    }
    for tail in TAILS:
        result["tail_events"][tail] = sorted(
            {g["tail_events"][tail] for g, _ in parts if tail in g["tail_events"]}
        )
        result[tail] = (
            str(rational(sum(w * Fraction(g[tail]) for g, w in parts)))
            if all(g[tail] is not None for g, _ in parts)
            else None
        )
    return result


def _contrast(spec, mixtures, ledger):
    keys(spec, {"target", "reference"}, "contrast", {"reference_multiplier", "epsilon"})
    for arm in ("target", "reference"):
        name = text(spec[arm], arm)
        if name not in mixtures or mixtures[name]["arm"] != arm:
            raise InputError(f"contrast.{arm}: name a mixture of that arm")
    target, ref = (mixtures[spec[k]] for k in ("target", "reference"))
    scale = rational(spec.get("reference_multiplier", 1), "reference_multiplier")
    epsilon = rational(spec.get("epsilon", 0), "epsilon")
    if scale <= 0 or not 0 <= epsilon <= 1:
        raise InputError("expected positive reference_multiplier and epsilon in [0,1]")
    events = sorted(
        set(target["tail_events"]["lower"]) | set(ref["tail_events"]["upper"])
    )
    lower, upper = target["lower"], ref["upper"]
    rec = {
        "target": spec["target"],
        "reference": spec["reference"],
        "reference_multiplier": str(scale),
        "epsilon": str(epsilon),
        "point_margin": None,
        "statistical_margin": None,
        "target_over_positive_reference_lower": None,
        "tail_events": events,
        "fixed_procedure_failure_bound": None,
    }
    if target["point"] is not None and ref["point"] is not None:
        rec["point_margin"] = str(
            rational(
                Fraction(target["point"]) - epsilon - scale * Fraction(ref["point"])
            )
        )
    if lower is not None and upper is not None:
        rec["statistical_margin"] = str(
            rational(Fraction(lower) - epsilon - scale * Fraction(upper))
        )
        if Fraction(upper) > 0:
            rec["target_over_positive_reference_lower"] = str(
                rational(Fraction(lower) / Fraction(upper))
            )
        rec["fixed_procedure_failure_bound"] = str(
            rational(sum(Fraction(ledger[e]["risk"]) for e in events))
        )
    return rec


def stratified_observations(request):
    from ..workflows.task_counts import verify_task_observations

    keys(
        request,
        {"schema", "schema_version", "design", "observations", "sampling"},
        "fixed-mixture request",
    )
    if (
        request["schema"] != REQUEST
        or require_int(request["schema_version"], "schema_version") != 3
    ):
        raise InputError("expected a version-3 task-observation request")
    sampling = _sampling(request["sampling"])
    design = keys(request["design"], {"groups", "mixtures"}, "design", {"contrasts"})
    obs = request["observations"]
    if (
        isinstance(obs, dict)
        and isinstance(obs.get("tasks"), list)
        and len(obs["tasks"]) > 8192
    ):
        raise BudgetError("at most 8192 observations per family")
    obs = verify_task_observations(obs, allow_missing_arm=True)
    shared = {
        "event": obs["event"],
        "bit_mapping": obs["bit_mapping"],
        "sampling": sampling,
        "estimand": "equal_planned_task_mean_within_group",
    }
    groups, ledger = _groups(design["groups"], obs["tasks"], shared)
    mixtures = {
        k: _mixture(k, v, groups)
        for k, v in _named(design["mixtures"], "mixtures", 128).items()
    }
    contrasts = {
        k: _contrast(v, mixtures, ledger)
        for k, v in _named(
            design.get("contrasts", {}), "contrasts", 128, empty=True
        ).items()
    }
    risk = rational(sum(Fraction(e["risk"]) for e in ledger.values()), "family risk")
    if risk >= 1:
        raise InputError("sum of planned unique tail risks must be below one")
    incomplete = any(g["missing_weight"] != "0" for g in groups.values())
    evaluated = (
        bool(ledger)
        and sampling["selection_mode"] == "prespecified"
        and sampling["independent_fixed_tasks"]
        and not incomplete
    )
    coverage = (
        1 - risk if evaluated and sampling["analysis_timing"] == "prospective" else None
    )
    return {
        "schema": RESULT,
        "schema_version": 3,
        "request_sha256": canonical_hash(request),
        "quantity": "fixed_weight_event_response",
        "sampling": sampling,
        "estimand": shared["estimand"],
        "analysis_state": "partial" if incomplete else "complete",
        "conclusion": (
            "incomplete_roster"
            if incomplete
            else "family_bound_under_declared_design"
            if coverage is not None
            else "retrospective_fixed_procedure"
            if evaluated
            else "descriptive_only"
        ),
        "observed_tasks": len(obs["tasks"]),
        "groups": groups,
        "mixtures": mixtures,
        "contrasts": contrasts,
        "coverage_events": ledger,
        "planned_family_failure_bound": str(risk) if ledger else None,
        "joint_coverage_at_least": str(coverage) if coverage is not None else None,
        "hardware_cost_certificate_issued": False,
    }


def contrast_label(name, contrast):
    return (
        f"{name}: {contrast['target']} minus {contrast['reference_multiplier']} × "
        f"{contrast['reference']} (tolerance {contrast['epsilon']})"
    )


def render_stratified(result, *, details=False):
    lines = [
        f"Fixed-weight event responses from {result['observed_tasks']} observed tasks. Each task has equal weight within its group."
    ]
    for name, mix in result["mixtures"].items():
        if mix["point"] is None:
            lo, hi = mix["missing_mass_range"]
            lines.append(
                f"{name}: missing tasks account for design weight {mix['missing_weight']}. Their unknown responses leave the weighted point estimate in [{lo}, {hi}] (probability scale)."
            )
        else:
            lines.append(
                f"{name}: observed response {response_percent_label(mix['point'], 6)}% ({mix['point']})."
            )
        for tail in TAILS:
            if mix[tail] is not None:
                rounding = ROUND_FLOOR if tail == "lower" else ROUND_CEILING
                value = decimal_string(100 * Fraction(mix[tail]), 6, rounding)
                lines.append(f"  Fixed-procedure {tail} endpoint: {value}%.")
                if details:
                    lines.append(f"  Exact {tail} endpoint: {mix[tail]}.")
    for name, c in result["contrasts"].items():
        if c["statistical_margin"] is not None:
            margin = decimal_string(100 * Fraction(c["statistical_margin"]), 6)
            lines.append(
                f"{contrast_label(name, c)}: statistical margin {margin} percentage points."
            )
        else:
            lines.append(f"{contrast_label(name, c)}: statistical margin unavailable.")
    uses = Counter(
        event for c in result["contrasts"].values() for event in c["tail_events"]
    )
    for event, n in uses.items():
        if n > 1:
            entry = result["coverage_events"][event]
            lines.append(
                f"{entry['group']} {entry['tail']} tail is shared by {n} contrasts and counted once."
            )
    count = len(result["coverage_events"])
    if count:
        lines.append(
            f"Family {result['sampling']['family_id']}: {count} distinct planned tail events with total risk {result['planned_family_failure_bound']}."
        )
    if result["joint_coverage_at_least"] is not None:
        lines.append(
            f"Joint coverage at least {probability_text(result['joint_coverage_at_least'])} for the declared response endpoints under the prespecified independent-task design."
        )
    elif "acquisition_evidence_required" in result:
        lines.append(
            "Current acquisition coverage: unverified. The endpoints use the procedure recorded as retrospective. Check the original acquisition protocol to establish when the comparisons were chosen."
        )
    elif result["sampling"]["analysis_timing"] == "retrospective":
        lines.append(
            "This retrospective analysis reports endpoints for the chosen procedure. The risk from selecting it after acquisition is unknown, so family coverage is unassigned."
        )
    else:
        lines.append(
            "Family coverage requires a complete task roster, comparisons chosen before acquisition and a fixed set of independent tasks with assigned tail risks."
        )
    positive_contrast = False
    for name, contrast in result["contrasts"].items():
        margin = contrast["statistical_margin"]
        if margin is None or Fraction(margin) <= 0:
            continue
        positive_contrast = True
        target, reference = contrast["target"], contrast["reference"]
        factor, epsilon = contrast["reference_multiplier"], contrast["epsilon"]
        if result["joint_coverage_at_least"] is None:
            lines.append(
                f"{name}: the fixed-procedure endpoints satisfy L({target}) > {factor} × U({reference}) + {epsilon}. Acquisition coverage is unassigned."
            )
        else:
            lines.append(
                f"{name}: on the declared joint coverage event, p({target}) > {factor} × p({reference}) + {epsilon}."
            )
    if positive_contrast:
        lines.append(
            "To exclude a preparation budget, establish a response bound for every preparation within it and an independent bound on the transfer from measurement to model."
        )
    if details:
        for event, entry in result["coverage_events"].items():
            lines.append(
                f"{entry['group']} {entry['tail']}: risk {entry['risk']}, event {event}."
            )
    return "\n".join(lines) + "\n"
