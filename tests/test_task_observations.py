"""One-reset task-mean allowance through the public counts API and CLI."""

import json
from fractions import Fraction

import pytest

from rcc_refcert import bound_from_counts
from rcc_refcert.bounds.scalar import InputError
from rcc_refcert.workflows import from_task_counts


@pytest.fixture
def request_data():
    return {
        "schema": "rcc-refcert.task-observation-request",
        "schema_version": 1,
        "observations": from_task_counts(
            [{"1": 3, "0": 1}, {"1": 1, "0": 1}],
            {"r": {"0": 3}},
            bit_mapping={
                "registers": [{"name": "c", "bits_lsb_first": ["a"]}],
                "axes": ["a"],
            },
            event={"axes": ["a"], "accepted": ["1"]},
        ),
        "budget": {
            "model": "paid_pure_reset_v1",
            "max_resets": 1,
            "width": 1,
            "epsilon": "1/20",
            "target_id": "T",
        },
        "sampling": {
            "method": "task_geometric_v1",
            "event_selection_mode": "prespecified",
            "analysis_role": "acquired_protocol",
            "selection_source": "frozen plan",
            "analysis_timing": "prospective",
            "independent_fixed_tasks": True,
            "target_risk": "1/6",
            "reference_risk": "1/8",
        },
    }


def test_exact_task_weight_and_enclosure(request_data):
    result = bound_from_counts(request_data)
    assert result["task_mean"] == {"target": "5/8", "reference": "0"}
    assert result["target_lower"] == "1/4"  # sqrt(3/4 * 1/2 * 1/6)
    assert result["reference_upper"] == "7/8"
    assert result["statistical_margin"] == str(
        Fraction(1, 4) - Fraction(1, 20) - 2 * Fraction(7, 8)
    )
    assert result["joint_coverage_at_least"] == "17/24"
    assert result["conclusion"] == "budget_not_excluded"
    assert result["evidence_layer"] == "observed_q_statistical_margin"


@pytest.mark.parametrize(
    "key,value",
    [
        ("event_selection_mode", "exploratory"),
        ("independent_fixed_tasks", False),
        ("event_selection_mode", None),
    ],
)
def test_requires_sampling_premises(request_data, key, value):
    if value is None:
        del request_data["sampling"][key]
    else:
        request_data["sampling"][key] = value
    result = bound_from_counts(request_data)
    assert result["task_mean"]["target"] == "5/8"
    assert result["statistical_margin"] is result["joint_coverage_at_least"] is None


@pytest.mark.parametrize(
    "field,value", [("hits", 2), ("shots", 5), ("raw_counts", {"1": 2, "0": 2})]
)
def test_replay_checks_inputs(request_data, field, value):
    request_data["observations"]["tasks"][0][field] = value
    with pytest.raises(InputError, match="hits or shots"):
        bound_from_counts(request_data)


def test_cli_keeps_exact_result(request_data, tmp_path):
    from rcc_refcert.cli import main

    path = tmp_path / "request.json"
    out = tmp_path / "result.json"
    path.write_text(json.dumps(request_data))
    assert (
        main(["bound", "counts", str(path), "--format", "json", "--output", str(out)])
        == 0
    )
    assert json.loads(out.read_text()) == bound_from_counts(request_data)


def test_unknown_pairing_and_missing_prespecification(request_data):
    s = request_data["sampling"]
    s["reference_pairing_basis"] = "arbitrary"
    with pytest.raises(InputError, match="pairing"):
        bound_from_counts(request_data)
    del s["reference_pairing_basis"], s["selection_source"]
    with pytest.raises(InputError, match="selection_source"):
        bound_from_counts(request_data)


def test_zero_margin_does_not_exclude(request_data):
    obs = request_data["observations"]
    request_data["observations"] = from_task_counts(
        [{"1": 1}] * 2,
        [{"0": 1}] * 2,
        bit_mapping=obs["bit_mapping"],
        event=obs["event"],
    )
    request_data["sampling"].update(target_risk="1/4", reference_risk="9/16")
    request_data["budget"]["epsilon"] = 0
    result = bound_from_counts(request_data)
    assert result["statistical_margin"] == "0"
    assert result["conclusion"] == "budget_not_excluded"


def test_new_request_budget_exit_code(request_data, tmp_path):
    from rcc_refcert.cli import main

    path = tmp_path / "too-many-tasks.json"
    request_data["observations"]["tasks"] = [None] * 8193
    path.write_text(json.dumps(request_data))
    assert main(["bound", "counts", str(path)]) == 1


def test_scaffold_new_csv_and_python_receiver(request_data, tmp_path):
    from rcc_refcert.bundle import inspect_analysis_bundle, verify_analysis_bundle
    from rcc_refcert.cli import main
    from rcc_refcert.workflows import save_workflow_bundle, scaffold_next_batch

    first = tmp_path / "first.rccbundle"
    save_workflow_bundle(first, request_data, bound_from_counts(request_data))
    target = tmp_path / "second"
    scaffold_next_batch(first, target)
    with pytest.raises(FileExistsError):
        scaffold_next_batch(first, target)
    request = json.loads((target / "next_batch_request.json").read_text())
    archived = inspect_analysis_bundle(first)["index"]
    assert (
        json.loads((target / "model.json").read_text())
        == archived["definitions"]["model.json"]
    )
    assert (
        request["budget"]["target_id"] is None and request["budget"]["epsilon"] is None
    )
    assert (
        request["observations"]["tasks"] == []
        and request["observations"]["bit_mapping"] is None
    )
    assert request["sampling"]["reference_pairing_basis"] == "undeclared"
    assert request["sampling"]["event_selection_mode"] == "exploratory"
    assert request["sampling"]["independent_fixed_tasks"] is False
    assert request["sampling"]["analysis_timing"] == "retrospective"
    assert request["sampling"]["frozen_method_source"] is None
    assert "selection_source" not in request["sampling"]
    assert main(["bound", "counts", str(target / "next_batch_request.json")]) == 2
    request["budget"].update(target_id="independent synthetic batch", epsilon="0")
    mapping = request_data["observations"]["bit_mapping"]
    request["observations"]["bit_mapping"] = mapping
    del request["observations"]["tasks"]  # External CSV supplies every task.
    path = target / "filled.json"
    path.write_text(json.dumps(request))
    csv = target / "counts.csv"
    csv.write_text(
        "task_id,arm,bitstring,count\n001,target,1,3\n001,target,0,1\n004,reference,0,5\n"
    )
    bundle = target / "new.rccbundle"
    assert (
        main(
            [
                "bound",
                "counts",
                str(path),
                "--counts-csv",
                str(csv),
                "--bundle",
                str(bundle),
            ]
        )
        == 0
    )
    request["observations"] = from_task_counts(
        {"001": {"1": 3, "0": 1}},
        {"004": {"0": 5}},
        bit_mapping=mapping,
        event=request["observations"]["event"],
    )
    fresh = verify_analysis_bundle(bundle)["fresh_result"]
    assert fresh == bound_from_counts(request)
    assert fresh["target_id"] == "independent synthetic batch"
    assert fresh["evidence_layer"] == "descriptive"


def test_sampling_belongs_to_the_acquisition_and_reset_factor(request_data):
    clean = bound_from_counts(request_data)
    request_data["observations"]["event_selection_mode"] = "exploratory"
    with pytest.raises(InputError, match="event_selection_mode"):
        bound_from_counts(request_data)
    del request_data["observations"]["event_selection_mode"]
    request_data["budget"]["max_resets"] = 2
    result = bound_from_counts(request_data)
    assert result["reference_factor"] == 4
    assert Fraction(result["statistical_margin"]) == Fraction(
        clean["statistical_margin"]
    ) - 2 * Fraction(clean["reference_upper"])
    assert result["evidence_layer"] == "observed_q_statistical_margin"


def test_independent_floor_and_new_batch(request_data, tmp_path):
    from rcc_refcert.workflows import save_workflow_bundle, scaffold_next_batch

    request_data["budget"].update(
        epsilon=0,
        max_resets=2,
        reference_floor={
            "independent_lower_bound": "1/4",
            "source": "independent model proof",
        },
    )
    result = bound_from_counts(request_data)
    assert result["reference_floor"]["precludes_exclusion_by_event"]
    archive = tmp_path / "floor.rccbundle"
    save_workflow_bundle(archive, request_data, result)
    scaffold_next_batch(archive, tmp_path / "next")
    req = json.loads((tmp_path / "next" / "next_batch_request.json").read_text())
    assert "reference_floor" not in req["budget"]
    assert "event_selection_mode" not in req["observations"]
    request_data["budget"]["reference_floor"]["independent_lower_bound"] = "1/5"
    weaker = bound_from_counts(request_data)
    assert not weaker["reference_floor"]["precludes_exclusion_by_event"]
    assert result["statistical_margin"] == weaker["statistical_margin"]


def test_freeze_definitions_across_cli_python_and_replay(
    request_data, tmp_path, monkeypatch
):
    from rcc_refcert.bundle import inspect_analysis_bundle, verify_analysis_bundle
    from rcc_refcert.cli import main
    from rcc_refcert.workflows import (
        load_task_definition,
        prepare_task_request,
        save_workflow_bundle,
        scaffold_next_batch,
    )

    defs = tmp_path / "defs"
    defs.mkdir()
    specdir = tmp_path / "input"
    specdir.mkdir()
    # The local file has the same name as the installed seed and different physics.
    counterfeit = load_task_definition("model", "builtin:paid_pure_reset_v1", width=1)
    counterfeit["free_pure_ancillas"] = True
    (defs / "paid_pure_reset_v1.json").write_text(json.dumps(counterfeit))
    (defs / "our_event.json").write_text('{"bit":"a","equals":1}')
    (specdir / "reference.json").write_text(
        json.dumps(load_task_definition("reference", "builtin:uniform", width=1))
    )
    request_data["budget"].update(
        model="builtin:paid_pure_reset_v1", reference="reference.json"
    )
    request_data["observations"]["event"] = "our_event"
    source = specdir / "request.json"
    source.write_text(json.dumps(request_data))
    archive = tmp_path / "archived.rccbundle"
    report = tmp_path / "result.json"
    monkeypatch.chdir(tmp_path)
    args = ["bound", "counts", str(source), "--defs-dir", str(defs)]
    assert (
        main(
            [
                *args,
                "--bundle",
                str(archive),
                "--format",
                "json",
                "--output",
                str(report),
            ]
        )
        == 0
    )
    result = json.loads(report.read_text())
    options = {"defs_dir": defs, "base_dir": specdir}
    assert bound_from_counts(request_data, **options) == result
    closed = prepare_task_request(request_data, **options)
    assert closed["budget"]["model"]["free_pure_ancillas"] is False
    save_workflow_bundle(tmp_path / "python.rccbundle", closed, result)
    assert main([*args, "--overwrite", "--output", str(defs / "our_event.json")]) == 2
    assert (
        main([*args, "--overwrite", "--bundle", str(specdir / "reference.json")]) == 2
    )
    request_data["budget"]["model"] = "paid_pure_reset_v1"
    with pytest.raises(InputError, match="proved fixed-width"):
        bound_from_counts(request_data, **options)
    (defs / "our_event.json").unlink()
    (specdir / "reference.json").unlink()
    assert verify_analysis_bundle(archive)["fresh_result"] == result
    scaffold_next_batch(archive, tmp_path / "next")
    scaffold = json.loads((tmp_path / "next/next_batch_request.json").read_text())
    assert scaffold["sampling"]["event_selection_mode"] == "exploratory"
    assert scaffold["budget"]["reference"] == closed["budget"]["reference"]
    assert scaffold["observations"]["event"] == {"bit": "a", "equals": 1}
    defs_idx = inspect_analysis_bundle(archive)["index"]["definitions"]
    assert defs_idx["event.json"] == scaffold["observations"]["event"]


def test_local_template_and_typed_model_binding(tmp_path, request_data):
    from rcc_refcert.workflows import load_task_definition

    (tmp_path / "site_event.json").write_text('{"template":"exact_bitstring"}')
    event = load_task_definition(
        "event",
        {"use": "site_event", "parameters": {"axes": ["a"], "bitstring": "1"}},
        defs_dir=tmp_path,
    )
    assert event == {"axes": ["a"], "accepted": ["1"]}
    model = load_task_definition("model", "builtin:paid_pure_reset_v1", width=1)
    model["free_pure_ancillas"] = 0
    request_data["budget"]["model"] = model
    with pytest.raises(InputError, match="proved fixed-width"):
        bound_from_counts(request_data)


def test_counterfactual_retains_endpoints_without_acquisition_coverage(request_data):
    observed = bound_from_counts(request_data)
    request_data["sampling"]["analysis_role"] = "counterfactual_mapping"
    other = bound_from_counts(request_data)
    assert (
        other["fixed_procedure_coverage_at_least"]
        == observed["joint_coverage_at_least"]
    )
    assert other["joint_coverage_at_least"] is None
    assert other["conclusion"] == "counterfactual_mapping_comparison"
    for key in ("target_lower", "reference_upper", "statistical_margin", "task_mean"):
        assert other[key] == observed[key]


def test_unknown_acquired_mapping_keeps_fixed_endpoints(request_data):
    acquired = bound_from_counts(request_data)
    del request_data["sampling"]["analysis_role"]
    pending = bound_from_counts(request_data)
    assert pending["joint_coverage_at_least"] is None
    assert pending["acquisition_evidence_required"] == "acquired_event_mapping"
    for key in ("statistical_margin", "target_lower", "reference_upper"):
        assert pending[key] == acquired[key]


def two_qubit_control():
    """Synthetic cards used to exercise the observed-counts input contract."""
    return {
        "schema": "rcc-refcert.task-observation-request",
        "schema_version": 1,
        "observations": from_task_counts(
            [{"11": 4}] * 128,
            [{"11": 1, "00": 3}] * 128,
            bit_mapping={
                "axes": ["a", "b"],
                "registers": [{"name": "c", "bits_lsb_first": ["a", "b"]}],
            },
            event={"axes": ["a", "b"], "accepted": ["11"]},
        ),
        "budget": {
            "model": "paid_pure_reset_v1",
            "max_resets": 1,
            "width": 2,
            "epsilon": "1/20",
            "target_id": "test control",
            "reference_floor": {
                "independent_lower_bound": "1/4",
                "source": "rank-one event on I/4",
            },
        },
        "sampling": {
            "method": "task_geometric_v1",
            "event_selection_mode": "prespecified",
            "analysis_role": "acquired_protocol",
            "analysis_timing": "prospective",
            "selection_source": "unit test protocol",
            "independent_fixed_tasks": True,
            "target_risk": "1/20",
            "reference_risk": "1/20",
            "reference_pairing_basis": "same_batch_same_basis",
        },
        "acquisition": {
            "id": "test-01",
            "device": "test apparatus",
            "period": "test interval",
            "measurement": "11 projection",
            "origin": "observed_counts",
        },
    }


def attach_observed_bias(request, dt="1/50", dr="1/25", kind="external_bound"):
    request["physical_transfer"] = {
        "scope_sha256": bound_from_counts(request)["physical_transfer_scope_sha256"],
        "layer": "observed_q_to_model_response",
        "kind": kind,
        "target_bias_upper": dt,
        "reference_bias_upper": dr,
        "failure_probability": "1/100",
        "target_source": "test target binding",
        "reference_source": "test reference",
        "model_source": "test model",
        "bias_source": "test one-sided bias bounds",
    }


@pytest.mark.parametrize(
    "change,decision",
    [
        ("positive", "budget_excluded_under_supplied_evidence"),
        ("equal", "budget_not_excluded"),
        ("negative", "budget_not_excluded"),
        ("hypothetical", "positive_conditional_scenario"),
        ("synthetic", "positive_conditional_scenario"),
        ("retrospective", "acquisition_qualification_required"),
        ("mapping", "acquisition_qualification_required"),
        ("anonymous", "batch_or_reference_evidence_required"),
        ("reused", "batch_or_reference_evidence_required"),
        ("sufficient", "budget_suffices_for_all_targets"),
        ("237/500", "reference_floor_blocks_exclusion"),
        ("19/40", "reference_floor_blocks_exclusion"),
        ("119/250", "reference_floor_blocks_exclusion"),
    ],
)
def test_batch_bound_observed_margin(change, decision):
    req = two_qubit_control()
    if "/" in change:
        req["budget"]["reference_floor"]["independent_lower_bound"] = change
    if change == "retrospective":
        req["sampling"]["analysis_timing"] = "retrospective"
    if change == "mapping":
        req["sampling"]["analysis_role"] = "counterfactual_mapping"
    if change == "anonymous":
        del req["acquisition"]
    if change == "synthetic":
        req["acquisition"]["origin"] = "synthetic_fixture"
    if change == "sufficient":
        req["budget"]["max_resets"] = 2
    if change == "reused":
        req["sampling"]["reference_pairing_basis"] = "reused_or_different_basis"
    margin = Fraction(bound_from_counts(req)["statistical_margin"])
    if change in ("equal", "negative"):
        attach_observed_bias(req, str(margin), 0 if change == "equal" else "1/100")
    else:
        attach_observed_bias(
            req, kind="hypothetical" if change == "hypothetical" else "external_bound"
        )
    result = bound_from_counts(req)
    transfer = result["physical_transfer"]
    assert transfer["decision"] == decision
    assert transfer["joint_coverage_at_least"] == (
        "89/100" if change == "positive" else None
    )
    if change == "equal":
        assert transfer["net_margin"] == "0"
    if change == "positive":
        assert float(Fraction(transfer["net_margin"])) == pytest.approx(0.2921689869)
        assert result["evidence_layer"] == "conditional_model_exclusion"


@pytest.mark.parametrize("field", ["id", "period", "device", "measurement", "origin"])
def test_observed_evidence_is_bound_to_acquisition(field):
    req = two_qubit_control()
    attach_observed_bias(req)
    req["acquisition"][field] = (
        "synthetic_fixture" if field == "origin" else "another acquisition"
    )
    with pytest.raises(InputError, match="must match this batch"):
        bound_from_counts(req)


@pytest.mark.parametrize("mapping", [False, True])
def test_recorded_bases_and_bound_equivalence(mapping, tmp_path):
    from rcc_refcert import verify_analysis_bundle
    from rcc_refcert.workflows import save_workflow_bundle

    req = two_qubit_control()
    for row in req["observations"]["tasks"]:
        row["measurement_basis"] = "ZZ" if row["arm"] == "target" else "rotated"
    if mapping:
        req["measurement_equivalence"] = {
            "common_effect": "logical |11><11|",
            "basis_labels": ["ZZ", "rotated"],
            "source": "constructed verified basis-change circuit for both arms",
        }
    attach_observed_bias(req)
    r = bound_from_counts(req)
    t = r["physical_transfer"]
    assert t["joint_coverage_at_least"] == ("89/100" if mapping else None)
    if mapping:
        assert t["decision"] == "budget_excluded_under_supplied_evidence"
        req["measurement_equivalence"]["source"] += " changed"
        with pytest.raises(InputError, match="must match this batch"):
            bound_from_counts(req)
    else:
        assert t["decision"] == "incompatible_model_evidence"
        assert len(t["model_conflicts"]["recorded_bases"]["rotated"]) == 128
        assert Fraction(r["statistical_margin"]) > 0
        path = tmp_path / "bases.rccbundle"
        save_workflow_bundle(path, req, r)
        assert verify_analysis_bundle(path)["fresh_result"] == r


@pytest.mark.parametrize("frozen", [True, False])
def test_requires_method_timing_for_model_coverage(frozen):
    req = two_qubit_control()
    del req["sampling"]["analysis_timing"]
    if frozen:
        req["sampling"]["frozen_method_source"] = (
            "dated test protocol with method and both risks"
        )
    attach_observed_bias(req)
    r = bound_from_counts(req)["physical_transfer"]
    assert r["decision"] == (
        "budget_excluded_under_supplied_evidence"
        if frozen
        else "method_timing_required"
    )
    assert r["joint_coverage_at_least"] == ("89/100" if frozen else None)


def test_terminal_margins_preserve_strict_sign():
    from rcc_refcert.bounds.scalar import signed_margin_text

    for value in [Fraction(1, 10**18), Fraction(-1, 10**18)]:
        assert Fraction(signed_margin_text(value)) == 100 * value
    assert signed_margin_text(Fraction(0)) == "0 (exact)"


@pytest.mark.parametrize("n,k", [(1, 0), (2, 1), (4, 1), (4, 3), (3, 3), (2, 4)])
def test_universal_reset_accuracy_includes_equality(n, k):
    from rcc_refcert.bounds.measurement_evidence import qualifies_at_tolerance

    bound = 1 - Fraction(1, 2 ** max(n - k, 0))
    assert qualifies_at_tolerance(n, k, bound)
    if bound:
        assert not qualifies_at_tolerance(n, k, bound - Fraction(1, 2**100))
    assert qualifies_at_tolerance(n, k, bound + Fraction(1, 2**100))
    assert not qualifies_at_tolerance(10**15, 1, Fraction(1, 2))
    assert qualifies_at_tolerance(10**15, 1, Fraction(1))


@pytest.mark.parametrize("gap", [Fraction(-1, 2**80), Fraction(0), Fraction(1, 2**80)])
def test_all_state_bound_is_independent_of_preparation_tolerance(gap):
    from rcc_refcert.bounds.measurement_evidence import qualify_model

    req = two_qubit_control()
    attach_observed_bias(req, dt="1/20", dr="1/100")
    result = bound_from_counts(req)
    result["reference_upper"] = "1/10"
    result["target_lower"] = str(
        Fraction(1, 20) + 4 * (Fraction(1, 10) + Fraction(1, 100)) + gap
    )
    qualify_model(req, result)
    t = result["physical_transfer"]
    assert ("model_conflicts" in t) == (gap > 0)
    if gap > 0:
        assert (
            t["decision"] == "incompatible_model_evidence"
            and t["joint_coverage_at_least"] is None
        )


def test_percentage_labels_preserve_interior_probabilities_and_zero():
    from fractions import Fraction

    from rcc_refcert.bounds.scalar import response_percent_label, signed_margin_text

    assert response_percent_label("999999/1000000") == "99.9999"
    assert response_percent_label(1) == "100"
    assert response_percent_label(0) == "0"
    assert response_percent_label(1 - Fraction(1, 10**60)).startswith("100 − ")
    for sign in (1, -1):
        assert Fraction(
            signed_margin_text(Fraction(sign, 10**8), places=3)
        ) == Fraction(sign, 10**6)
    assert signed_margin_text(Fraction(0), places=3) == "0 (exact)"


def test_report_uses_only_evidence_from_the_matching_calculation(tmp_path):
    from copy import deepcopy

    from rcc_refcert.bounds import render_record

    req = two_qubit_control()
    measured = deepcopy(req)
    attach_observed_bias(req)
    result = bound_from_counts(req)
    source = req["physical_transfer"]["bias_source"]
    report = render_record(result, request=req)
    assert source in next(s for s in report.splitlines() if "excludes this budget" in s)
    without_request = render_record(result)
    assert "declared weighted observed-response bias bound of 1/10" in without_request
    assert "matching request or analysis bundle" in without_request
    for other in (
        measured,
        {
            **req,
            "physical_transfer": {
                **req["physical_transfer"],
                "bias_source": "other evidence",
            },
        },
    ):
        with pytest.raises(InputError, match="does not match the recorded result"):
            render_record(result, request=other)
    event = req["observations"]["event"]
    (tmp_path / "event.json").write_text(json.dumps(event), encoding="utf-8")
    req["observations"]["event"] = "event.json"
    assert render_record(result, request=req, base_dir=tmp_path) == report


@pytest.mark.parametrize(
    "timing,source,qualified",
    [
        (None, None, False),
        ("retrospective", "later analysis", False),
        ("prospective", None, True),
        (None, "dated protocol: method and both tail risks", True),
    ],
)
def test_acquisition_coverage_requires_frozen_analysis(
    request_data, timing, source, qualified, tmp_path, capsys
):
    from rcc_refcert.cli import main
    from rcc_refcert.workflows import verify_analysis_bundle

    sampling = request_data["sampling"]
    sampling.pop("analysis_timing", None)
    if timing:
        sampling["analysis_timing"] = timing
    if source:
        sampling["frozen_method_source"] = source
    result = bound_from_counts(request_data)
    assert result["joint_coverage_at_least"] == ("17/24" if qualified else None)
    assert (result["target_lower"], result["reference_upper"]) == ("1/4", "7/8")
    source_path = tmp_path / "input.json"
    archive = tmp_path / "result.rccbundle"
    source_path.write_text(json.dumps(request_data))
    command = ["bound", "counts", str(source_path)]
    assert main([*command, "--bundle", str(archive)]) == 0
    report = capsys.readouterr().out
    assert ("Joint coverage of the target" in report) == qualified
    assert main([*command, "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert verify_analysis_bundle(archive)["fresh_result"] == result


def test_data_selected_risks_do_not_gain_nominal_coverage(request_data):
    from itertools import product

    p, q = Fraction(1, 25), Fraction(24, 25)
    mass = Fraction()
    sampling = request_data["sampling"]
    sampling.pop("analysis_timing", None)
    for t, r in product((0, 1), repeat=2):
        sampling.update(
            target_risk="49/1000" if t else "1/1000",
            reference_risk="1/1000" if t else "49/1000",
        )
        obs = request_data["observations"]
        request_data["observations"] = from_task_counts(
            {str(t): 1}, {str(r): 1}, bit_mapping=obs["bit_mapping"], event=obs["event"]
        )
        result = bound_from_counts(request_data)
        assert result["joint_coverage_at_least"] is None
        if (
            Fraction(result["target_lower"]) <= p
            and Fraction(result["reference_upper"]) >= q
        ):
            mass += (p if t else 1 - p) * (q if r else 1 - q)
    assert mass == Fraction(576, 625)


def test_first_example_reports_open_budget_before_negative_margin():
    from rcc_refcert.bounds import load_template
    from rcc_refcert.bounds.task_observations import render_task_observations

    result = bound_from_counts(load_template("task-counts"))
    body = render_task_observations(result)
    assert body.index("These data do not rule out") < body.index("-152.605")
    assert "one paid pure reset" in body
    assert "retrospectively" in body
