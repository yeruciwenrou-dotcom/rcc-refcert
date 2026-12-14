import json
from copy import deepcopy
from fractions import Fraction

import pytest

from rcc_refcert import bound_from_counts, verify_analysis_bundle
from rcc_refcert.bounds.scalar import InputError
from rcc_refcert.cli import main
from rcc_refcert.workflows import from_task_counts, scaffold_next_batch


def design():
    mapping = {"registers": [{"name": "c", "bits_lsb_first": ["x"]}], "axes": ["x"]}
    event = {"bit": "x", "equals": 1}
    obs = from_task_counts(
        {"01": {"1": 4}},
        {"a": {"1": 1}, "b": {"0": 9}, "c": {"0": 2}},
        bit_mapping=mapping,
        event=event,
    )
    return {
        "schema": "rcc-refcert.task-observation-request",
        "schema_version": 3,
        "sampling": {
            "family_id": "batch-A",
            "acquisition_id": "lab/1",
            "method": "stratified_task_geometric_v1",
            "selection_mode": "prespecified",
            "analysis_timing": "prospective",
            "independent_fixed_tasks": True,
            "design_source": "plan signed before acquisition",
        },
        "observations": obs,
        "design": {
            "groups": {
                "T": {"arm": "target", "task_ids": ["01"], "risks": {"lower": "1/16"}},
                "H0": {
                    "arm": "reference",
                    "task_ids": ["a", "b"],
                    "risks": {"upper": "1/32"},
                },
                "H1": {
                    "arm": "reference",
                    "task_ids": ["c"],
                    "risks": {"upper": "1/32"},
                },
            },
            "mixtures": {
                "target": {"T": 1},
                "uniform": {"H0": "1/2", "H1": "1/2"},
                "polar": {"H0": "3/4", "H1": "1/4"},
            },
            "contrasts": {
                "first": {"target": "target", "reference": "uniform"},
                "second": {
                    "target": "target",
                    "reference": "polar",
                    "reference_multiplier": 2,
                    "epsilon": "1/20",
                },
            },
        },
    }


def test_exact_task_mixture_and_family_union():
    r = bound_from_counts(design())
    assert r["groups"]["H0"]["point"] == "1/2"  # Pooling shots would give 1/10.
    assert [r["mixtures"][k]["point"] for k in ("uniform", "polar")] == ["1/4", "3/8"]
    assert r["contrasts"]["second"]["point_margin"] == "1/5"
    assert (
        r["contrasts"]["first"]["tail_events"]
        == r["contrasts"]["second"]["tail_events"]
    )
    assert len(r["coverage_events"]) == 3
    assert r["joint_coverage_at_least"] == "7/8"
    assert r["contrasts"]["second"]["fixed_procedure_failure_bound"] == "1/8"


def test_fingerprint_binds_evidence_direction_contract_and_family():
    d = design()
    initial = bound_from_counts(d)["groups"]["H0"]["tail_events"]["upper"]
    d["design"]["groups"]["H0"]["task_ids"].reverse()
    d["observations"]["tasks"].reverse()
    assert bound_from_counts(d)["groups"]["H0"]["tail_events"]["upper"] == initial

    def changed(f):
        a = deepcopy(d)
        f(a)
        return bound_from_counts(a)["groups"]["H0"]["tail_events"]["upper"]

    assert changed(lambda a: a["sampling"].update(family_id="other")) != initial
    assert changed(lambda a: a["sampling"].update(acquisition_id="other")) != initial
    assert (
        changed(lambda a: a["design"]["groups"]["H0"]["risks"].update(upper="1/64"))
        != initial
    )
    row = next(r for r in d["observations"]["tasks"] if r["task_id"] == "b")
    row.update(raw_counts={"0": 3}, shots=3)
    assert bound_from_counts(d)["groups"]["H0"]["tail_events"]["upper"] != initial


def test_missing_tasks_keep_their_fractional_mass_including_empty_groups():
    d = design()
    d["observations"]["tasks"] = [
        r for r in d["observations"]["tasks"] if r["task_id"] not in ("b", "c")
    ]
    r = bound_from_counts(d)
    assert r["groups"]["H0"]["missing_task_ids"] == ["b"]
    mix = r["mixtures"]["polar"]
    assert (mix["point"], mix["missing_weight"], mix["missing_mass_range"]) == (
        None,
        "5/8",
        ["3/8", "1"],
    )
    assert mix["upper"] is None and r["joint_coverage_at_least"] is None
    d["design"]["groups"]["H1"]["task_ids"] = []
    d["design"]["mixtures"]["only_T"] = {"T": 1, "H1": 0}
    r = bound_from_counts(d)
    assert r["mixtures"]["only_T"]["point"] == "1"
    assert r["groups"]["H1"]["missing_weight"] == "1"


@pytest.mark.parametrize(
    "change",
    [
        "weight",
        "overlap",
        "union",
        "role",
        "name",
        "cross_arm",
        "unknown",
        "annotation",
        "negative",
    ],
)
def test_invalid_design(change):
    d = design()
    groups = d["design"]["groups"]
    mixes = d["design"]["mixtures"]
    if change == "weight":
        mixes["polar"]["H0"] = "1/2"
    if change == "overlap":
        groups["H1"]["task_ids"].append("a")
    if change == "union":
        groups["H1"]["risks"]["upper"] = "31/32"
    if change == "role":
        groups["T"]["arm"] = "reference"
    if change == "name":
        d["design"]["contrasts"]["first"]["reference"] = "absent"
    if change == "cross_arm":
        mixes["polar"] = {"T": "1/2", "H0": "1/2"}
    if change == "unknown":
        groups["H0"]["task_ids"].remove("b")
    if change == "annotation":
        d["observations"]["tasks"][0]["stratum"] = "H0"
    if change == "negative":
        mixes["polar"] = {"H0": "2", "H1": "-1"}
    with pytest.raises(InputError):
        bound_from_counts(d)


def test_selection_independence_and_timing():
    for field, value in [
        ("analysis_timing", "retrospective"),
        ("selection_mode", "exploratory"),
        ("independent_fixed_tasks", False),
    ]:
        d = design()
        d["sampling"][field] = value
        r = bound_from_counts(d)
        assert r["joint_coverage_at_least"] is None
        assert (r["mixtures"]["uniform"]["upper"] is not None) == (
            field == "analysis_timing"
        )
        assert r["mixtures"]["uniform"]["point"] == "1/4"


def test_csv_bundle_and_scaffold(tmp_path):
    d = design()
    d["observations"]["tasks"] = []
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(d))
    counts = tmp_path / "counts.csv"
    counts.write_text(
        "task_id,arm,bitstring,count,stratum\n01,target,1,4,T\na,reference,1,1,H0\nb,reference,0,9,H0\nc,reference,0,2,H1\n"
    )
    package = tmp_path / "r.rccbundle"
    assert (
        main(
            [
                "bound",
                "counts",
                str(plan),
                "--counts-csv",
                str(counts),
                "--bundle",
                str(package),
            ]
        )
        == 0
    )
    record = verify_analysis_bundle(package)
    assert record["historical_results_supported"]
    assert Fraction(record["fresh_result"]["mixtures"]["uniform"]["point"]) == Fraction(
        1, 4
    )
    scaffold_next_batch(package, tmp_path / "next")
    n = json.loads((tmp_path / "next/next_batch_request.json").read_text())
    assert n["design"]["mixtures"] == d["design"]["mixtures"]
    assert not n["design"]["groups"]["T"]["task_ids"]
    assert (
        n["sampling"]["family_id"] is None
        and not n["sampling"]["independent_fixed_tasks"]
    )


def test_unscheduled_populations_have_distinct_planned_risks():
    d = design()
    for g in ("missing-A", "missing-B"):
        d["design"]["groups"][g] = {
            "arm": "reference",
            "task_ids": [],
            "risks": {"upper": "1/32"},
        }
    result = bound_from_counts(d)
    assert len(result["coverage_events"]) == 5
    assert result["planned_family_failure_bound"] == "3/16"
    assert result["joint_coverage_at_least"] is None


def test_scaled_inequality_for_equal_responses_depends_on_coverage():
    from rcc_refcert.bounds.stratified_observations import render_stratified

    d = design()
    for group, entry in d["design"]["groups"].items():
        entry["task_ids"] = [f"{group}-{i}" for i in range(32)]
    arms = {"target": {}, "reference": {}}
    for group in d["design"]["groups"].values():
        arms[group["arm"]].update({name: {"1": 1} for name in group["task_ids"]})
    d["observations"] = from_task_counts(
        arms["target"],
        arms["reference"],
        bit_mapping=d["observations"]["bit_mapping"],
        event=d["observations"]["event"],
    )
    d["design"]["contrasts"] = {
        "same": {
            "target": "target",
            "reference": "uniform",
            "reference_multiplier": "1/2",
            "epsilon": 0,
        }
    }
    result = bound_from_counts(d)
    assert all(Fraction(mix["point"]) == 1 for mix in result["mixtures"].values())
    assert Fraction(result["contrasts"]["same"]["statistical_margin"]) > 0
    assert "p(target) > 1/2 × p(uniform) + 0" in render_stratified(result)
    d["sampling"]["analysis_timing"] = "retrospective"
    text = render_stratified(bound_from_counts(d))
    assert "L(target) > 1/2 × U(uniform) + 0" in text and "p(target) >" not in text
    d["sampling"]["analysis_timing"] = "prospective"
    d["design"]["contrasts"] = {}
    text = render_stratified(bound_from_counts(d))
    assert (
        "for the declared response endpoints" in text and "these contrasts" not in text
    )
