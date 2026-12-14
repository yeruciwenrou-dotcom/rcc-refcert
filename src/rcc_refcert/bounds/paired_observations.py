"""Matched task contrasts with the pair or block as a declared independent unit."""

from collections import defaultdict
from decimal import ROUND_CEILING
from fractions import Fraction

from .contracts import canonical_hash, keys, text
from .scalar import (
    BudgetError,
    InputError,
    decimal_string,
    probability_text,
    rational,
    require_int,
    signed_margin_text,
)
from .task_observations import REQUEST, RESULT, _lower_endpoint

GEOMETRIC = "paired_geometric_v1"
HOEFFDING = "paired_hoeffding_v1"


def _planned_pairs(design):
    if not isinstance(design, list) or not design:
        raise InputError("comparison.pairs: supply the planned pair roster")
    if len(design) > 4096:
        raise BudgetError("at most 4096 planned pairs")
    pairs = {}
    assigned = {}
    for row in design:
        keys(row, {"pair_id", "target", "reference"}, "planned pair", {"block"})
        pair = text(row["pair_id"], "pair_id")
        if pair in pairs:
            raise InputError(f"repeated planned pair {pair}")
        block = text(row["block"], "block") if "block" in row else None
        for arm in ("target", "reference"):
            task = text(row[arm], f"planned pair {arm} task_id")
            if task in assigned:
                raise InputError(f"task_id {task} occurs twice in the pair roster")
            assigned[task] = (pair, arm, block)
        pairs[pair] = row
    return pairs, assigned


def _mean(values):
    return sum(values, Fraction(0)) / len(values)


def _interval(units, point, tail, method):
    if method == GEOMETRIC:
        # Affine transform to [0,1]. The old task kernel rounds each root down.
        low = 2 * _lower_endpoint([(1 + x) / 2 for x in units], tail) - 1
        high = 1 - 2 * _lower_endpoint([(1 - x) / 2 for x in units], tail)
        return low, high
    from .information import hoeffding_radius

    radius = 2 * hoeffding_radius(len(units), tail).upper
    return max(Fraction(-1), point - radius), min(Fraction(1), point + radius)


def paired_observations(request):
    from ..workflows.task_counts import verify_task_observations

    keys(
        request,
        {"schema", "schema_version", "observations", "comparison", "sampling"},
        "paired observation request",
    )
    if (
        request["schema"] != REQUEST
        or require_int(request["schema_version"], "schema_version") != 2
    ):
        raise InputError("expected a version-2 paired observation request")
    comparison = keys(
        request["comparison"],
        {"target_label", "reference_label", "pairs"},
        "comparison",
    )
    labels = {k: text(comparison[k], k) for k in ("target_label", "reference_label")}
    if labels["target_label"] == labels["reference_label"]:
        raise InputError("supply distinct comparison arm labels")
    sampling = keys(
        request["sampling"],
        {
            "method",
            "independent_unit",
            "independent_fixed_units",
            "selection_mode",
            "risk_per_tail",
        },
        "paired sampling",
        {"design_source", "method_timing"},
    )
    unit = sampling["independent_unit"]
    method = sampling["method"]
    if unit not in ("pair", "block") or method not in (GEOMETRIC, HOEFFDING):
        raise InputError(
            "supply independent_unit pair or block and a supported paired method"
        )
    mode = sampling["selection_mode"]
    timing = sampling.get("method_timing", "prospective")
    if timing not in ("prospective", "retrospective"):
        raise InputError("method_timing: expected prospective or retrospective")
    independent = sampling["independent_fixed_units"]
    if mode not in ("prespecified", "exploratory") or type(independent) is not bool:
        raise InputError("declare selection_mode and boolean independent_fixed_units")
    if mode == "prespecified" or "design_source" in sampling:
        text(sampling.get("design_source"), "sampling.design_source")
    risk = rational(sampling["risk_per_tail"], "risk_per_tail")
    if not 0 < risk < Fraction(1, 2):
        raise InputError("risk_per_tail must be strictly between zero and one half")

    pairs, assigned = _planned_pairs(comparison["pairs"])
    if unit == "block" and any("block" not in row for row in pairs.values()):
        raise InputError("block analysis requires a planned block for each pair")
    obs = request["observations"]
    if (
        isinstance(obs, dict)
        and isinstance(obs.get("tasks"), list)
        and len(obs["tasks"]) > 8192
    ):
        raise BudgetError("at most 8192 paired tasks")
    observed = verify_task_observations(obs, allow_missing_arm=True)["tasks"]
    rates = {}
    for row in observed:
        task = row["task_id"]
        if task not in assigned:
            raise InputError(
                f"task_id {task!r} is missing from the planned pair roster"
            )
        pair, arm, block = assigned[task]
        if (
            row["arm"] != arm
            or row.get("pair_id", pair) != pair
            or row.get("block", block) != block
        ):
            raise InputError(
                f"arm, pair_id or block disagrees with the roster for task {task}"
            )
        rates[task] = Fraction(row["hits"], row["shots"])

    missing = sorted(assigned.keys() - rates.keys())
    differences = []
    blocks = defaultdict(list)
    for row in pairs.values():
        t, r = row["target"], row["reference"]
        if t in rates and r in rates:
            difference = rates[t] - rates[r]
            differences.append(difference)
            if "block" in row:
                blocks[row["block"]].append(difference)
    units = (
        differences if unit == "pair" else [_mean(group) for group in blocks.values()]
    )
    point = _mean(units) if units and not missing else None
    if point is not None:
        rational(point, "paired mean")
    result = {
        "schema": RESULT,
        "schema_version": 2,
        "request_sha256": canonical_hash(request),
        "analysis_state": "partial" if missing else "complete",
        "quantity": "paired_event_rate_difference",
        **labels,
        "method": method,
        "estimand": "equal_pair_expected_difference"
        if unit == "pair"
        else "equal_block_expected_within_block_pair_mean_difference",
        "independent_unit": unit,
        "independent_fixed_units_declared": independent,
        "selection_mode": mode,
        "design_source": sampling.get("design_source"),
        "planned_pairs": len(pairs),
        "complete_pairs": len(differences),
        "observed_tasks": len(rates),
        "planned_blocks": len(
            {row["block"] for row in pairs.values() if "block" in row}
        ),
        "missing_task_ids": missing,
        "observed_complete_pair_mean": str(
            rational(_mean(differences), "observed complete-pair mean")
        )
        if differences
        else None,
        "point_difference": str(point) if point is not None else None,
        "risk_per_tail": str(risk),
        "confidence_interval": None,
        "coverage_at_least": None,
        "conclusion": "incomplete_pair_roster" if missing else "descriptive_only",
    }
    if point is not None and independent and mode == "prespecified":
        lo, hi = _interval(units, point, risk, method)
        result.update(
            confidence_interval={"lower": str(lo), "upper": str(hi)},
            coverage_at_least=str(1 - 2 * risk),
            conclusion="positive_difference"
            if lo > 0
            else "negative_difference"
            if hi < 0
            else "difference_unresolved",
        )
    if "method_timing" in sampling:
        result["method_timing"] = timing
        if timing == "retrospective":
            result["fixed_procedure_coverage_at_least"] = result["coverage_at_least"]
            result["coverage_at_least"] = None
            if result["confidence_interval"] is not None:
                result["conclusion"] = "retrospective_sensitivity_interval"
    return result


def render_paired(result, *, details=False):
    lines = [
        f"Event-rate difference: {result['target_label']} minus {result['reference_label']}.",
        f"Complete pairs: {result['complete_pairs']} of {result['planned_pairs']}.",
    ]
    if result["independent_fixed_units_declared"]:
        lines.append(
            f"The declared independent unit is the {result['independent_unit']}."
        )
    if result["independent_unit"] == "block":
        lines.append(
            f"Each of the {result['planned_blocks']} blocks has equal weight. Pairs within a block also have equal weight."
        )
    point = result["point_difference"]
    if point is not None:
        descriptive = result["confidence_interval"] is None
        value = signed_margin_text(Fraction(point), places=7 if descriptive else 5)
        exact = f" ({point})" if descriptive else ""
        lines.append(f"Observed difference: {value} percentage points{exact}.")
    if result["confidence_interval"] is not None:
        ci = result["confidence_interval"]
        lo, hi = Fraction(ci["lower"]), Fraction(ci["upper"])
        interval = f"[{decimal_string(100 * lo, 5)}, {decimal_string(100 * hi, 5, ROUND_CEILING)}] percentage points"
        if "acquisition_evidence_required" in result:
            lines.append(
                f"Fixed-procedure interval: {interval}. Current acquisition coverage: unverified. Use the acquisition protocol to record when the interval method was chosen in sampling.method_timing."
            )
        elif result["coverage_at_least"] is None:
            lines.append(
                f"Retrospective sensitivity interval: {interval}. The event and roster were fixed in advance. The interval method was chosen later, so coverage for this acquisition is unassigned."
            )
        else:
            lines.append(
                f"Two-sided interval: {interval}, coverage at least {probability_text(result['coverage_at_least'])} under the declared design."
            )
        if (lo > 0 or hi < 0) and result["coverage_at_least"] is not None:
            arm = result["target_label"] if lo > 0 else result["reference_label"]
            lines.append(f"The interval places the higher event rate in {arm}.")
        elif lo <= 0 <= hi:
            lines.append(
                "The interval includes zero, so the ordering remains unresolved."
            )
    elif result["missing_task_ids"]:
        count = len(result["missing_task_ids"])
        missing = (
            "One planned task is missing."
            if count == 1
            else f"{count} planned tasks are missing."
        )
        lines.append(f"{missing} The planned contrast remains unresolved.")
        if result["observed_complete_pair_mean"] is not None:
            mean = result["observed_complete_pair_mean"]
            lines.append(
                "Mean observed difference across the available complete pairs "
                f"(equal pair weights): {signed_margin_text(Fraction(mean), places=5)} "
                f"percentage points ({mean})."
            )
    else:
        lines.append(
            "This comparison is descriptive. An interval with acquisition coverage requires fixed independent units and an event, pairing and method specified before acquisition."
        )
    if details:
        lines.append(
            f"Method: {result['method']}. Design source: {result['design_source'] or 'unspecified'}."
        )
        if result["missing_task_ids"]:
            lines.append("Missing task IDs: " + ", ".join(result["missing_task_ids"]))
        if result["confidence_interval"]:
            lines.append(f"Exact interval: [{ci['lower']}, {ci['upper']}].")
    return "\n".join(lines) + "\n"
