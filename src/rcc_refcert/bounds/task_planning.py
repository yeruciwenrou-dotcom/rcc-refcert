"""Independent-task planning under the same geometric endpoint policy as observations."""

from fractions import Fraction
from functools import cache

from .contracts import keys
from .scalar import BudgetError, InputError, rational, require_int
from .task_observations import geometric_lower_root, reset_factor

REQUEST = "rcc-refcert.task-count-plan"


def _allocation(p_target, p_reference, risks, epsilon, factor, limit):
    def endpoint(response, risk):
        @cache
        def lower(n):
            if (
                max(
                    response.numerator.bit_length() - 1,
                    response.denominator.bit_length() - 1,
                )
                * n
                + max(risk.numerator.bit_length(), risk.denominator.bit_length())
                > 200_000
            ):
                raise BudgetError(
                    "constant-response planning exceeds exact product budget"
                )
            product = response**n * risk
            if (
                max(product.numerator.bit_length(), product.denominator.bit_length())
                > 200_000
            ):
                raise BudgetError(
                    "constant-response planning exceeds exact product budget"
                )
            return geometric_lower_root(product, n)

        return lower

    target = endpoint(p_target, risks[0])
    complement = endpoint(1 - p_reference, risks[1])

    def passes(t, r):
        return target(t) - epsilon > factor * (1 - complement(r))

    answer = {
        "target_response": str(p_target),
        "reference_response": str(p_reference),
        "minimum_total": None,
        "allocations": [],
        "minimum_equal_per_arm": None,
    }
    if p_target - epsilon <= factor * p_reference:
        return {**answer, "status": "no_positive_limiting_margin"}
    high = 1
    while high < limit and not passes(high, high):
        high = min(limit, 2 * high)
    if not passes(high, high):
        return {**answer, "status": "no_solution_within_per_arm_limit"}
    low = 0
    while high - low > 1:
        mid = (high + low) // 2
        if passes(mid, mid):
            high = mid
        else:
            low = mid
    answer["minimum_equal_per_arm"] = high
    best = 2 * high
    # At this total at least the balanced solution exists. Every improvement
    # or tie lies on or below it. For fixed t the reference requirement is monotone.
    r = min(limit, best - 1)
    for t in range(1, min(limit, best - 1) + 1):
        r = min(r, best - t)
        if r < 1:
            break
        if not passes(t, r):
            continue
        while r > 1 and passes(t, r - 1):
            r -= 1
        if t + r < best:
            best = t + r
            answer["allocations"].clear()
        answer["allocations"].append({"target": t, "reference": r})
    answer.update(status="minimum_within_per_arm_limit", minimum_total=best)
    return answer


def plan_task_counts(request):
    """Plan fixed independent tasks at the supplied response levels."""
    keys(
        request,
        {
            "schema",
            "schema_version",
            "max_resets",
            "epsilon",
            "target_risk",
            "reference_risk",
        },
        "task plan",
        {"scenario", "max_tasks_per_arm"},
    )
    if (
        request["schema"] != REQUEST
        or require_int(request["schema_version"], "schema_version") != 1
    ):
        raise InputError("unsupported task plan schema or version")
    factor = reset_factor(request["max_resets"])
    epsilon = rational(request["epsilon"], "epsilon")
    risks = [rational(request[k], k) for k in ("target_risk", "reference_risk")]
    if not 0 <= epsilon <= 1 or min(risks) <= 0 or sum(risks) >= 1:
        raise InputError(
            "epsilon must be in [0,1]; both tail risks must be positive with sum below one"
        )
    limit = require_int(request.get("max_tasks_per_arm", 4096), "max_tasks_per_arm", 1)
    if limit > 4096:
        raise BudgetError("the observation route supports at most 4096 tasks per arm")
    scenario = None
    if "scenario" in request:
        sc = keys(
            request["scenario"], {"target_response", "reference_response"}, "scenario"
        )
        t, r = (rational(sc[k], k) for k in ("target_response", "reference_response"))
        if min(t, r) < 0 or max(t, r) > 1:
            raise InputError("scenario responses must be in [0,1]")
        scenario = _allocation(t, r, risks, epsilon, factor, limit)
    return {
        "schema": "rcc-refcert.task-count-plan-result",
        "schema_version": 1,
        "max_resets": request["max_resets"],
        "epsilon": str(epsilon),
        "target_risk": str(risks[0]),
        "reference_risk": str(risks[1]),
        "max_tasks_per_arm": limit,
        "endpoint_policy": "task_geometric_v1_floor80",
        "ideal_floor": _allocation(
            Fraction(1), Fraction(0), risks, epsilon, factor, limit
        ),
        "constant_response_scenario": scenario,
        "power_guarantee": False,
    }


def render_task_plan(result):
    resets = result["max_resets"]
    budget = "one paid pure reset" if resets == 1 else f"{resets} paid pure resets"
    limit = result["max_tasks_per_arm"]
    unit = "task" if limit == 1 else "tasks"
    lines = [
        f"Minimum independent tasks for a positive statistical allowance (at most {limit} {unit} per arm).",
        f"Budget: at most {budget} on every path. Trace-distance tolerance: {result['epsilon']}. Tail risks: target {result['target_risk']}, reference {result['reference_risk']}.",
    ]
    for key, label in (
        ("ideal_floor", "Ideal response floor"),
        ("constant_response_scenario", "Constant-response scenario"),
    ):
        row = result[key]
        if row is None:
            continue
        lines.append(
            f"{label} assumes target response {row['target_response']} and reference response {row['reference_response']} in every task."
        )
        if row["minimum_total"] is None:
            reason = (
                "even infinitely many tasks would leave the limiting margin at or below zero"
                if row["status"] == "no_positive_limiting_margin"
                else "the per-arm task limit is too small for a positive margin"
            )
            lines.append(f"{label}: {reason}.")
            continue
        pairs = ", ".join(
            f"({p['target']}, {p['reference']})" for p in row["allocations"]
        )
        lines.append(
            f"{label}: {row['minimum_total']} tasks total; target/reference {pairs}. Equal allocation: {row['minimum_equal_per_arm']} per arm."
        )
    if result["constant_response_scenario"] is not None:
        lines.append(
            "The scenario assumes the stated response in every task. Estimating the probability of reaching a positive margin also requires a model of variation between tasks."
        )
    return "\n".join(lines) + "\n"
