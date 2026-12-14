"""Independent-task allocations and the statistical meaning of a scenario."""

import json
from decimal import Inexact, localcontext
from fractions import Fraction

import pytest

from rcc_refcert import plan_task_counts
from rcc_refcert.bounds.scalar import BudgetError, InputError
from rcc_refcert.cli import main


def plan(k=1, **options):
    return dict(
        schema="rcc-refcert.task-count-plan",
        schema_version=1,
        max_resets=k,
        epsilon="1/20",
        target_risk="1/2000",
        reference_risk="1/1000",
        **options,
    )


def test_strict_boundary_ties_and_scenarios(tmp_path):
    scenario = {"target_response": "10441/16384", "reference_response": "16833/131072"}
    request = plan(scenario=scenario)
    with localcontext() as ctx:
        ctx.traps[Inexact] = True
        out = plan_task_counts(request)
    ideal, observed = out["ideal_floor"], out["constant_response_scenario"]
    assert (ideal["minimum_total"], ideal["minimum_equal_per_arm"]) == (37, 19)
    assert ideal["allocations"] == [
        {"target": n, "reference": 37 - n} for n in range(13, 18)
    ]
    assert (observed["minimum_total"], observed["minimum_equal_per_arm"]) == (90, 48)
    assert observed["allocations"] == [
        {"target": n, "reference": 90 - n} for n in range(33, 36)
    ]
    assert out["power_guarantee"] is False
    fp, op = tmp_path / "plan.json", tmp_path / "out.json"
    fp.write_text(json.dumps(request))
    assert (
        main(["bound", "plan-tasks", str(fp), "--format", "json", "--output", str(op)])
        == 0
    )
    assert json.loads(op.read_text()) == out


def test_two_resets_and_caps():
    ideal = plan_task_counts(plan(2))["ideal_floor"]
    assert (ideal["minimum_total"], ideal["minimum_equal_per_arm"]) == (60, 34)
    assert ideal["allocations"] == [{"target": 19, "reference": 41}]
    limited = plan_task_counts(plan(max_tasks_per_arm=18))["ideal_floor"]
    assert limited["status"] == "no_solution_within_per_arm_limit"
    assert limited["minimum_total"] is None
    bound = plan_task_counts(
        plan(scenario={"target_response": "1/4", "reference_response": "1/10"})
    )
    assert (
        bound["constant_response_scenario"]["status"] == "no_positive_limiting_margin"
    )
    for k, exc in [(0, InputError), (True, InputError), (256, BudgetError)]:
        with pytest.raises(exc):
            plan_task_counts(plan(k))


def test_minima_match_small_exhaustive_grid():
    # For a perfect response and dyadic risks, independently bracket each root
    # by integer comparison on the archived grid, then enumerate every allocation.
    scale = 1 << 80

    def endpoint(n, risk_den):
        lo, hi = 0, scale + 1
        while hi - lo > 1:
            m = (lo + hi) // 2
            if risk_den * m**n <= scale**n:
                lo = m
            else:
                hi = m
        return Fraction(lo, scale)

    request = plan(max_tasks_per_arm=16)
    request.update(target_risk="1/4", reference_risk="1/4", epsilon="0")
    row = plan_task_counts(request)["ideal_floor"]
    lower = {i: endpoint(i, 4) for i in range(1, 17)}
    pairs = [(t, r) for t in lower for r in lower if lower[t] > 2 * (1 - lower[r])]
    best = min(t + r for t, r in pairs)
    assert row["allocations"] == [
        {"target": t, "reference": r} for t, r in pairs if t + r == best
    ]


def test_planning_report_carries_the_assumptions_that_set_its_allocation():
    from rcc_refcert.bounds.task_planning import render_task_plan

    for level in ("3/4", "750001/1000000"):
        result = plan_task_counts(
            plan(
                max_tasks_per_arm=160,
                scenario={"target_response": level, "reference_response": "1/8"},
            )
        )
        text = render_task_plan(result)
        for field in (
            level,
            "1/8",
            "1/20",
            "1/2000",
            "1/1000",
            "160",
            "69",
            "(26, 43)",
            "36 per arm",
        ):
            assert field in text
