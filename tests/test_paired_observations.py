import json
from copy import deepcopy
from fractions import Fraction

import pytest

from rcc_refcert import bound_from_counts, verify_analysis_bundle
from rcc_refcert.bounds import render_record
from rcc_refcert.bounds.scalar import InputError
from rcc_refcert.cli import main
from rcc_refcert.workflows import (
    from_task_counts,
    scaffold_next_batch,
)

LAYOUT = {"registers": [{"name": "z", "bits_lsb_first": ["x"]}], "axes": ["x"]}
EVENT = {"bit": "x", "equals": 1}


def request(unit="pair", method="paired_geometric_v1"):
    # Each pair has its own denominator on each arm.
    obs = from_task_counts(
        {"01": {"1": 1}, "02": {"0": 4}, "03": {"0": 7}},
        {"11": {"1": 0, "0": 2}, "12": {"1": 0, "0": 5}, "13": {"1": 0, "0": 6}},
        bit_mapping=LAYOUT,
        event=EVENT,
    )
    return {
        "schema": "rcc-refcert.task-observation-request",
        "schema_version": 2,
        "observations": obs,
        "comparison": {
            "target_label": "crop",
            "reference_label": "full",
            "pairs": [
                {
                    "pair_id": str(i),
                    "target": "0" + str(i),
                    "reference": "1" + str(i),
                    "block": b,
                }
                for i, b in [(1, "A"), (2, "B"), (3, "B")]
            ],
        },
        "sampling": {
            "method": method,
            "independent_unit": unit,
            "method_timing": "prospective",
            "independent_fixed_units": True,
            "selection_mode": "prespecified",
            "design_source": "paired protocol",
            "risk_per_tail": "1/8",
        },
    }


@pytest.mark.parametrize("method", ["paired_geometric_v1", "paired_hoeffding_v1"])
def test_unequal_blocks_change_estimand_and_preserve_range(method):
    for unit, expected in [("pair", "1/3"), ("block", "1/2")]:
        result = bound_from_counts(request(unit, method))
        assert result["point_difference"] == expected
        assert result["coverage_at_least"] == "3/4"
        ci = result["confidence_interval"]
        assert (
            -1
            <= Fraction(ci["lower"])
            <= Fraction(expected)
            <= Fraction(ci["upper"])
            <= 1
        )
        assert result["conclusion"] == "difference_unresolved"


def test_root_sign_and_zero_factors():
    data = request()
    ci = bound_from_counts(data)["confidence_interval"]
    assert ci["upper"] == "1"
    # X=(1+D)/2 = (1,1/2,1/2): exact grid floor from integer inequalities.
    root = (Fraction(ci["lower"]) + 1) / 2
    assert root**3 <= Fraction(1, 32) < (root + Fraction(1, 2**80)) ** 3
    data["comparison"]["target_label"], data["comparison"]["reference_label"] = (
        "full",
        "crop",
    )
    for row in data["comparison"]["pairs"]:
        row["target"], row["reference"] = row["reference"], row["target"]
    for row in data["observations"]["tasks"]:
        row["arm"] = {"target": "reference", "reference": "target"}[row["arm"]]
    rev = bound_from_counts(data)
    assert rev["confidence_interval"] == {
        "lower": "-1",
        "upper": str(-Fraction(ci["lower"])),
    }


def test_no_inference_for_exploration_or_missing_units(tmp_path):
    data = request()
    for key, value in [
        ("selection_mode", "exploratory"),
        ("independent_fixed_units", False),
    ]:
        alt = deepcopy(data)
        alt["sampling"][key] = value
        assert bound_from_counts(alt)["confidence_interval"] is None
    data["observations"]["tasks"] = [
        r
        for r in data["observations"]["tasks"]
        if r["task_id"] not in ("02", "12", "03")
    ]
    res = bound_from_counts(data)
    assert res["point_difference"] is None and res["coverage_at_least"] is None
    assert res["observed_complete_pair_mean"] == "1"
    assert "+100.00000 percentage points (1)" in render_record(res)
    assert res["missing_task_ids"] == ["02", "03", "12"]
    path = tmp_path / "req.json"
    path.write_text(json.dumps(data))
    out = tmp_path / "missing.rccbundle"
    assert main(["bound", "counts", str(path), "--bundle", str(out)]) == 0
    assert verify_analysis_bundle(out)["fresh_result"] == res
    scaffold_next_batch(out, tmp_path / "next")
    next_request = json.loads((tmp_path / "next/next_batch_request.json").read_text())
    assert next_request["comparison"]["pairs"] == []
    assert next_request["sampling"]["selection_mode"] == "exploratory"
    assert "design_source" not in next_request["sampling"]


@pytest.mark.parametrize(
    "case",
    [
        "reused_task",
        "duplicate_pair",
        "wrong_arm",
        "wrong_block",
        "wrong_pair",
        "unknown_task",
        "no_block",
        "float_risk",
        "missing_source",
    ],
)
def test_invalid_pair_design(case):
    data = request("block")
    pairs = data["comparison"]["pairs"]
    row = data["observations"]["tasks"][0]
    if case == "reused_task":
        pairs[1]["target"] = pairs[0]["target"]
    elif case == "duplicate_pair":
        pairs[1]["pair_id"] = pairs[0]["pair_id"]
    elif case == "wrong_arm":
        row["arm"] = "reference"
    elif case == "wrong_block":
        row["block"] = "other"
    elif case == "wrong_pair":
        row["pair_id"] = "other"
    elif case == "unknown_task":
        row["task_id"] = "new"
    elif case == "no_block":
        del pairs[1]["block"]
    elif case == "float_risk":
        data["sampling"]["risk_per_tail"] = 0.25
    else:
        del data["sampling"]["design_source"]
    with pytest.raises(InputError):
        bound_from_counts(data)


def test_only_one_arm_can_be_retained_for_missing_pairs():
    data = request()
    data["observations"] = from_task_counts(
        {"01": {"1": 1}}, {}, bit_mapping=LAYOUT, event=EVENT, allow_missing_arm=True
    )
    res = bound_from_counts(data)
    assert res["complete_pairs"] == 0 and res["observed_complete_pair_mean"] is None
    assert res["analysis_state"] == "partial" and res["confidence_interval"] is None


@pytest.mark.parametrize(
    "ones_arm,risk,conclusion",
    [
        ("target", "1/8", "difference_unresolved"),
        ("reference", "1/8", "difference_unresolved"),
        ("target", "1/4", "positive_difference"),
        ("reference", "1/4", "negative_difference"),
    ],
)
def test_decision_uses_strict_sign_at_boundary(ones_arm, risk, conclusion):
    data = request()
    data["sampling"]["risk_per_tail"] = risk
    for row in data["observations"]["tasks"]:
        bit = int(row["arm"] == ones_arm)
        row.update(raw_counts={str(bit): 1}, shots=1, hits=bit)
    result = bound_from_counts(data)
    assert result["conclusion"] == conclusion
    if risk == "1/8":
        assert "0" in result["confidence_interval"].values()


def test_partial_csv_with_decimal_risk_roundtrips(tmp_path):
    data = request()
    data["observations"]["tasks"] = []
    path = tmp_path / "paired.json"
    path.write_text(json.dumps(data).replace('"1/8"', "0.125"))
    counts = tmp_path / "tasks.csv"
    counts.write_text("task_id,arm,bitstring,count,pair_id,block\n01,target,1,6,1,A\n")
    bundle = tmp_path / "test.rccbundle"
    assert (
        main(
            [
                "bound",
                "counts",
                str(path),
                "--counts-csv",
                str(counts),
                "--bundle",
                str(bundle),
            ]
        )
        == 0
    )
    replay = verify_analysis_bundle(bundle)
    assert replay["historical_results_supported"]
    result = replay["fresh_result"]
    assert result["risk_per_tail"] == "1/8" and result["observed_tasks"] == 1
    assert result["point_difference"] is None and result["confidence_interval"] is None


def test_retroactive_block_method_preserves_interval_without_acquisition_coverage():
    data = request("block")
    prospective = bound_from_counts(data)
    data["sampling"]["method_timing"] = "retrospective"
    sensitivity = bound_from_counts(data)
    assert sensitivity["coverage_at_least"] is None
    assert (
        sensitivity["fixed_procedure_coverage_at_least"]
        == prospective["coverage_at_least"]
    )
    assert sensitivity["confidence_interval"] == prospective["confidence_interval"]


def test_replay_retains_method_timing_and_acquisition_evidence(tmp_path):
    from rcc_refcert.workflows import save_workflow_bundle

    data = request("block")
    del data["sampling"]["method_timing"]
    current = bound_from_counts(data)
    assert current["coverage_at_least"] is None
    assert current["acquisition_evidence_required"] == "analysis_method_timing"
    dest = tmp_path / "missing.rccbundle"
    save_workflow_bundle(dest, data, current)
    assert verify_analysis_bundle(dest)["fresh_result"] == current
    for timing in ("prospective", "retrospective"):
        data["sampling"]["method_timing"] = timing
        revised = bound_from_counts(data)
        dest = tmp_path / (timing + ".rccbundle")
        save_workflow_bundle(dest, data, revised)
        assert verify_analysis_bundle(dest)["fresh_result"] == revised
        assert revised["confidence_interval"] == current["confidence_interval"]
        assert revised["coverage_at_least"] == (
            "3/4" if timing == "prospective" else None
        )
