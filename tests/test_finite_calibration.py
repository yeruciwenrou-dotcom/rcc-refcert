import json
from copy import deepcopy
from fractions import Fraction as F

import pytest

from rcc_refcert import bound_from_counts, verify_analysis_bundle
from rcc_refcert.bounds.effects import binary_readout_preimage
from rcc_refcert.bounds.finite_calibration import (
    _common_channel_possible,
    project_binary_box,
)
from rcc_refcert.bounds.scalar import InputError, Interval
from rcc_refcert.cli import main
from rcc_refcert.workflows import from_task_counts, scaffold_next_batch


def example(n=100, h=10):
    obs = from_task_counts(
        {"t": {"1": 360, "0": 152}},
        {"r": {"1": 96, "0": 416}},
        bit_mapping={
            "registers": [{"name": "c", "bits_lsb_first": ["x"]}],
            "axes": ["x"],
        },
        event={"bit": "x", "equals": 1},
    )
    return {
        "schema": "rcc-refcert.task-observation-request",
        "schema_version": 4,
        "budget": {
            "model": "paid_pure_reset_v1",
            "target_id": "first",
            "width": 1,
            "max_resets": 1,
            "epsilon": "1/20",
        },
        "observations": obs,
        "sampling": {
            "method": "finite_binary_cp_v1",
            "origin": "synthetic_fixture",
            "family_id": "family-1",
            "acquisition_id": "batch-1",
            "fixed_n_iid": True,
            "planned_shots": {
                "target": 512,
                "reference": 512,
                "false_positive": n,
                "false_negative": n,
            },
            "risk_per_tail": "1/1000",
            "selection_mode": "prespecified",
            "analysis_timing": "prospective",
            "design_source": "frozen fixture",
        },
        "calibration": {
            "id": "probes",
            "scope": "same event and classical assignment for the full fixture",
            "known_probes": True,
            "common_channel": True,
            "false_positive": {"task_id": "a", "shots": n, "hits": h},
            "false_negative": {"task_id": "b", "shots": n, "hits": h},
        },
    }


def transfer(d, bias, kind="external_bound"):
    return {
        "scope_sha256": bound_from_counts(d)["physical_transfer_scope_sha256"],
        "layer": "corrected_p_to_model_response",
        "kind": kind,
        "target_bias_upper": bias,
        "reference_bias_upper": 0,
        "failure_probability": "1/100",
        "target_source": "target binding",
        "reference_source": "uniform reference realization",
        "model_source": "free and paid operation qualification",
        "bias_source": "independent residual p-layer uncertainty",
    }


@pytest.mark.parametrize(
    "a,b,q",
    [
        ("1/10", "1/5", ("1/4", "1/2")),
        ("9/10", "4/5", ("3/10", "2/5")),
        ("1/2", "1/2", ("1/2", "1/2")),
        ("1/2", "1/2", ("3/5", "7/10")),
    ],
)
def test_point_boxes_reproduce_established_preimage(a, b, q):
    old = binary_readout_preimage(*q, a, b)
    iv = project_binary_box(Interval.point(a), Interval.point(b), Interval(*map(F, q)))
    assert (None if iv is None else (iv.lower, iv.upper)) == old


def test_compatible_marginals_can_require_different_channels():
    a = Interval(F(0), F(1))
    b = Interval.point("1/2")
    assert project_binary_box(a, b, Interval(F(9, 10), F(1))) is not None
    assert project_binary_box(a, b, Interval(F(0), F(1, 10))) is not None
    assert not _common_channel_possible(a, b, F(9, 10), F(1, 10))
    d = example()
    d["sampling"]["planned_shots"].update(
        target=1024, reference=1024, false_positive=1, false_negative=100
    )
    for r in d["observations"]["tasks"]:
        h = 1024 if r["arm"] == "target" else 0
        r.update(raw_counts={"0": 1024 - h, "1": h}, hits=h, shots=1024)
    d["calibration"]["false_positive"].update(hits=0, shots=1)
    d["calibration"]["false_negative"].update(hits=50)
    res = bound_from_counts(d)
    assert (
        res["conclusion"] == "incompatible_shared_channel"
        and res["corrected_margin_lower"] is None
    )


def test_shared_risk_and_small_large_calibration():
    small = bound_from_counts(example())
    large = bound_from_counts(example(1024, 102))
    assert small["observed_q"] == large["observed_q"]
    assert small["corrected_margin_lower"] == "-309412331877289/4192783557668980"
    assert F(large["corrected_margin_lower"]) > F(15, 100)
    assert large["calibrated_joint_coverage_at_least"] == "497/500"
    claims = large["claim_events"]
    assert len(set(claims["target"]) & set(claims["reference"])) == 4
    assert len(large["coverage_events"]) == 6
    assert large["evidence_layer"] == "calibrated_p_statistical_margin"


def test_residual_bound_is_strict_and_scoped():
    d = example(1024, 102)
    d["budget"]["width"] = 2  # a one-reset exclusion is possible in this register
    d["sampling"]["origin"] = "observed_counts"  # exercise declaration handling only
    d["physical_transfer"] = transfer(d, "1/20")
    out = bound_from_counts(d)
    assert out["physical_transfer"]["joint_coverage_at_least"] == "123/125"
    assert (
        out["physical_transfer"]["decision"]
        == "budget_excluded_under_supplied_evidence"
    )
    d["physical_transfer"]["target_bias_upper"] = out["corrected_margin_lower"]
    out = bound_from_counts(d)
    assert (
        out["physical_transfer"]["net_margin"] == "0"
        and out["physical_transfer"]["decision"] == "budget_not_excluded"
    )
    d["calibration"]["id"] = "other"
    with pytest.raises(InputError, match="match this batch"):
        bound_from_counts(d)


@pytest.mark.parametrize(
    "change",
    [
        "duplicate",
        "bad_scope",
        "midstream",
        "out_of_range",
        "invalid_origin",
        "integer",
        "type",
        "risk",
        "width",
    ],
)
def test_bad_inputs(change):
    d = example()
    if change == "duplicate":
        d["calibration"]["false_negative"]["task_id"] = "t"
    elif change == "bad_scope":
        d["physical_transfer"] = transfer(d, 0)
        d["physical_transfer"]["layer"] = "observed_q"
    elif change == "midstream":
        d["sampling"]["planned_shots"]["target"] -= 1
    elif change == "out_of_range":
        d["sampling"]["planned_shots"]["reference"] = 4097
    elif change == "invalid_origin":
        d["sampling"]["origin"] = "measured_or_synthetic"
    elif change == "integer":
        d["calibration"]["false_positive"]["hits"] = True
    elif change == "type":
        d["calibration"]["known_probes"] = 1
    elif change == "risk":
        d["sampling"]["risk_per_tail"] = "1/6"
    else:
        d["budget"]["width"] = 0
    with pytest.raises(InputError):
        bound_from_counts(d)


def test_selection_and_missing_conditions_do_not_erase_observed_counts():
    d = example()
    for k in ("known_probes", "common_channel"):
        alternative = deepcopy(d)
        alternative["calibration"][k] = False
        res = bound_from_counts(alternative)
        assert res["observed_q"] and not res["corrected_p"]
        assert res["calibrated_joint_coverage_at_least"] is None
    d["sampling"]["analysis_timing"] = "retrospective"
    r = bound_from_counts(d)
    assert r["corrected_p"] and not r["calibrated_joint_coverage_at_least"]
    d["sampling"]["selection_mode"] = "exploratory"
    r = bound_from_counts(d)
    assert not r["observed_q"] and r["totals"]["target"]["hits"] == 360


def test_partial_plan_archives_and_scaffold_forgets_probe_evidence(tmp_path):
    d = example()
    d["calibration"]["false_positive"] = None
    d["observations"]["tasks"] = []
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(d))
    table = tmp_path / "counts.csv"
    table.write_text(
        "task_id,arm,bitstring,count\nt,target,1,360\nt,target,0,152\nr,reference,1,96\nr,reference,0,416\n"
    )
    archive = tmp_path / "partial.rccbundle"
    assert (
        main(
            [
                "bound",
                "counts",
                str(p),
                "--counts-csv",
                str(table),
                "--bundle",
                str(archive),
            ]
        )
        == 0
    )
    report = verify_analysis_bundle(archive)
    assert report["historical_results_supported"] and report["fresh_result"][
        "missing_planned_shots"
    ] == {"false_positive": 100}
    assert (
        report["fresh_result"]["observed_q"]
        and not report["fresh_result"]["corrected_p"]
    )
    scaffold_next_batch(archive, tmp_path / "next")
    n = json.loads((tmp_path / "next/next_batch_request.json").read_text())
    assert n["sampling"]["family_id"] is None and not n["sampling"]["fixed_n_iid"]
    assert (
        n["calibration"]["false_negative"] is None and n["calibration"]["scope"] is None
    )
    assert n["budget"]["target_id"] is None and "physical_transfer" not in n


@pytest.mark.parametrize("resets", [1, 2])
def test_sufficient_budget_precludes_exclusion_even_with_external_evidence(resets):
    d = example(1024, 102)
    d["budget"]["max_resets"] = resets
    d["sampling"]["origin"] = "observed_counts"
    d["physical_transfer"] = transfer(d, 0)
    result = bound_from_counts(d)
    assert result["physical_transfer"]["decision"] == "budget_suffices_for_all_targets"
    assert result["observed_q"]
    assert result["model_budget_status"] == "budget_suffices_for_all_targets"


@pytest.mark.parametrize("case", ["basis", "dimension", "sufficient"])
def test_calibrated_model_conflicts_preserve_response_coverage(case):
    req = example(1024, 0)
    req["sampling"]["origin"] = "observed_counts"
    req["budget"].update(width=2, max_resets=2 if case == "sufficient" else 1)
    if case != "basis":
        for row in req["observations"]["tasks"]:
            bit = "1" if row["arm"] == "target" else "0"
            row.update(raw_counts={bit: 512}, hits=int(bit) * 512)
    else:
        for row in req["observations"]["tasks"]:
            row["measurement_basis"] = "XX" if row["arm"] == "target" else "ZZ"
    req["physical_transfer"] = transfer(req, 0)
    r = bound_from_counts(req)
    t = r["physical_transfer"]
    assert t["decision"] == (
        "budget_suffices_for_all_targets"
        if case == "sufficient"
        else "incompatible_model_evidence"
    )
    assert t["joint_coverage_at_least"] is None
    assert ("recorded_bases" if case == "basis" else "all_state_bound") in t[
        "model_conflicts"
    ]
    assert r["calibrated_joint_coverage_at_least"] == "497/500"


def test_transferred_evidence_names_its_source_in_forwarded_reports(tmp_path, capsys):
    import xml.etree.ElementTree as ET

    pytest.importorskip("matplotlib")
    d = example(1024, 102)
    d["budget"]["width"] = 2
    d["sampling"]["origin"] = "observed_counts"
    source = "Constructed bias bound for this test."
    d["physical_transfer"] = transfer(d, "1/20")
    d["physical_transfer"]["bias_source"] = source
    request, bundle, plot = [
        tmp_path / name for name in ("case.json", "case.rccbundle", "case.svg")
    ]
    request.write_text(json.dumps(d))
    assert (
        main(
            [
                "bound",
                "counts",
                str(request),
                "--plot",
                str(plot),
                "--bundle",
                str(bundle),
            ]
        )
        == 0
    )
    assert source in capsys.readouterr().out
    assert main(["bound", "counts", str(request), "--details"]) == 0
    detailed = capsys.readouterr().out
    assert source in detailed and d["physical_transfer"]["model_source"] in detailed
    assert main(["bundle", "verify", str(bundle)]) == 0
    assert source in capsys.readouterr().out
    labels = ET.parse(plot).getroot().findall(".//{http://www.w3.org/2000/svg}text")
    assert source in " ".join("".join(label.itertext()) for label in labels)


def test_calibrated_report_carries_the_residual_bias_into_its_verdict():
    from rcc_refcert.bounds import render_record

    request = example(1024, 102)
    request["budget"]["width"] = 2
    request["sampling"]["origin"] = "observed_counts"
    request["physical_transfer"] = transfer(request, "1/20")
    result = bound_from_counts(request)
    report = render_record(result, request=request)
    assert request["physical_transfer"]["bias_source"] in next(
        line for line in report.splitlines() if "excludes this budget" in line
    )
    assert "declared weighted residual bias bound" in render_record(result)


def joint_example(hits, *, n=100, errors=10, dr=0, budget=1, epsilon="1/20"):
    d = example(n, errors)
    d["sampling"]["origin"] = "observed_counts"
    d["budget"].update(width=2, max_resets=budget, epsilon=epsilon)
    row = next(r for r in d["observations"]["tasks"] if r["arm"] == "reference")
    row.update(hits=hits, raw_counts={"0": 512 - hits, "1": hits})
    d["physical_transfer"] = dict(
        transfer(d, 0), reference_bias_upper=str(dr), failure_probability=0
    )
    return d


@pytest.mark.parametrize("hits", range(45, 67))
def test_shared_channel_excludes_even_unrestricted_state(hits):
    out = bound_from_counts(joint_example(hits))
    t = out["physical_transfer"]
    assert t["decision"] == "incompatible_model_evidence"
    assert t["joint_coverage_at_least"] is None
    assert out["calibrated_joint_coverage_at_least"] == "497/500"
    assert "shared_channel" in t["model_conflicts"]["all_state_bound"]


def test_shared_channel_boundary_and_orientations():
    critical = F(17013162485719, 1057125650203816)

    def decision(*args, **kw):
        return bound_from_counts(joint_example(*args, **kw))["physical_transfer"]

    assert (
        decision(60, dr=critical - F(1, 2**32))["decision"]
        == "incompatible_model_evidence"
    )
    for dr in [critical, critical + F(1, 2**32), F(1, 50)]:
        assert (
            decision(60, dr=dr)["decision"] == "budget_excluded_under_supplied_evidence"
        )
    assert decision(70)["decision"] == "budget_excluded_under_supplied_evidence"
    assert decision(96)["decision"] == "budget_not_excluded"
    for n, h in [(100, 90), (10, 5), (2, 1)]:
        assert "model_conflicts" not in decision(60, n=n, errors=h)
    assert decision(60, epsilon="1/5")["decision"] == "incompatible_model_evidence"
    t = decision(60, budget=2)
    assert t["decision"] == "budget_suffices_for_all_targets"
    assert "all_state_bound" in t["model_conflicts"]


@pytest.mark.parametrize("revision", [6, 7])
def test_joint_conflict_replays_the_previous_calculation(tmp_path, revision):
    from rcc_refcert.bounds.task_observations import _analyze_tasks
    from rcc_refcert.workflows.bundles import _write_json_bundle
    from rcc_refcert.workflows.research_bundles import _index, _request_digest, producer

    req = joint_example(60)
    old = _analyze_tasks(req, revision=revision)
    assert (
        old["physical_transfer"]["decision"]
        == "budget_excluded_under_supplied_evidence"
    )
    path = tmp_path / "old.rccbundle"
    _write_json_bundle(
        path,
        req,
        old,
        overwrite=False,
        version=6,
        kind=req["schema"],
        request_digest=_request_digest(req),
        author=producer(),
        index=_index(req, old, revision),
    )
    v = verify_analysis_bundle(path)
    assert v["historical_results_supported"] and not v["current_result_matches_archive"]
    assert (
        v["fresh_result"]["physical_transfer"]["decision"]
        == "incompatible_model_evidence"
    )
