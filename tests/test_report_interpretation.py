"""A reader of the report should reach the same conclusion as a JSON consumer."""

import json
from fractions import Fraction
from xml.etree import ElementTree

import pytest
from test_task_observations import attach_observed_bias, two_qubit_control
from test_workflow_unresolved_diagnostics import _unresolved

from rcc_refcert import bound_from_counts
from rcc_refcert.bounds import render_record
from rcc_refcert.bounds.cli import load_template
from rcc_refcert.cli import main
from rcc_refcert.workflows import from_task_counts, load_workflow_template
from rcc_refcert.workflows.render import render_workflow_result
from rcc_refcert.workflows.studies import study_template


@pytest.mark.parametrize("gap", ["channel", "probe", "none"])
@pytest.mark.parametrize("prospective", [True, False])
def test_coverage_follows_each_available_layer(tmp_path, capsys, gap, prospective):
    req = load_template("calibrated")
    if not prospective:
        req["sampling"]["analysis_timing"] = "retrospective"
    if gap == "channel":
        req["calibration"]["common_channel"] = False
    if gap == "probe":
        req["sampling"]["planned_shots"]["false_negative"] += 1
    source, saved, bundle = (
        tmp_path / f for f in ("in.json", "out.txt", "run.rccbundle")
    )
    source.write_text(json.dumps(req))
    args = ["bound", "counts", str(source)]
    assert main([*args, "--bundle", str(bundle)]) == 0
    direct = capsys.readouterr().out
    assert main([*args, "--output", str(saved)]) == 0
    assert saved.read_text() == direct
    assert main(["bundle", "verify", str(bundle)]) == 0
    assert direct in capsys.readouterr().out
    assert main([*args, "--format", "json"]) == 0
    record = json.loads(capsys.readouterr().out)
    assert record["observed_joint_coverage_at_least"] == (
        "499/500" if prospective else None
    )
    assert (record["analysis_state"] == "partial") == (gap != "none")
    for report in (direct, render_record(record, details=True)):
        assert "9.58630" in report
        assert ("99.8%" in report) == prospective
        assert ("99.4%" in report) == (prospective and gap == "none")
        assert ("unassigned" in report) == (not prospective)
        assert ("corrected responses (p)" in report) == (gap == "none")
        if gap == "probe":
            assert (
                "1 false-negative probe shot" in report
                and "{'false_negative'" not in report
            )
        if not prospective:
            assert (
                "supply a bound" not in report
                and "supply an independent bound" not in report
            )
            if gap == "none":
                assert "new batch" in report


def test_no_promise_of_a_budget_test_from_nonpositive_corrected_margin():
    req = load_template("calibrated")
    req["observations"]["tasks"][0].update(hits=120, raw_counts={"1": 120, "0": 392})
    report = render_record(bound_from_counts(req))
    assert "-42.4720" in report
    assert "cannot exclude" in report and "supply" not in report


@pytest.mark.parametrize("case", ["negative", "zero", "equal", "exceeds"])
def test_bias_explanation_requires_a_positive_initial_margin(case):
    req = two_qubit_control()
    rows = req["observations"]["tasks"]
    if case == "negative":
        req["observations"]["tasks"] = rows[:2] + rows[-2:]
    initial = Fraction(bound_from_counts(req)["statistical_margin"])
    if case == "zero":
        req["budget"]["epsilon"] = str(initial + Fraction(req["budget"]["epsilon"]))
    dt = str(initial) if case in ("equal", "exceeds") else "0"
    attach_observed_bias(req, dt, "1/100" if case == "exceeds" else "0")
    result = bound_from_counts(req)
    assert result["physical_transfer"]["decision"] == "budget_not_excluded"
    assert (result["physical_transfer"]["net_margin"] == "0") == (
        case in ("equal", "zero")
    )
    report = render_record(result, request=req)
    assert ("before adjustment" in report) == (case in ("negative", "zero"))
    assert ("exhausts" in report) == (case == "equal")
    assert ("exceeds the positive" in report) == (case == "exceeds")
    assert ("below -100" in report) == (case == "negative")


def test_zero_reset_budget_does_not_suggest_impossible_range():
    req = load_template("task-counts")
    req["budget"].update(max_resets=0, epsilon="0")
    assert "below -100" not in render_record(bound_from_counts(req))


@pytest.mark.parametrize("sign", [1, 0, -1])
def test_pair_sign_and_inconclusive_interval(sign):
    req = load_template("paired")
    for row, n in zip(req["observations"]["tasks"][::3], [10000, 10000 + sign]):
        row.update(raw_counts={"1": 1, "0": n - 1}, shots=n, hits=1)
    res = bound_from_counts(req)
    report = render_record(res)
    line = next(line for line in report.splitlines() if "Observed difference" in line)
    if sign:
        value = Fraction(line.split()[2])
        assert value * sign > 0 and abs(value) < Fraction(1, 10**6)
    else:
        assert "0 (exact)" in line
    assert "ordering remains unresolved" in report


def test_stratified_estimate_below_one():
    req = load_template("stratified")
    req["observations"]["tasks"][0].update(
        raw_counts={"1": 9999999, "0": 1}, hits=9999999, shots=10000000
    )
    assert "99.99999%" in render_record(bound_from_counts(req))


@pytest.mark.parametrize(
    "epsilon, expected",
    [
        ("12500001/100000000", "-1e-06"),
        ("1/8", "0"),
        ("12499999/100000000", "+1e-06"),
        ("1/2", "-37.5"),
        ("1/20", "+7.5"),
    ],
)
def test_statistical_margin_keeps_its_sign_clear_of_the_row_label(
    tmp_path, monkeypatch, epsilon, expected
):
    pytest.importorskip("matplotlib")
    from rcc_refcert.bounds import task_plots

    request = two_qubit_control()
    request["budget"].pop("reference_floor")
    request["budget"]["epsilon"] = epsilon
    request["sampling"].update(target_risk="1/4", reference_risk="169/256")
    request["observations"] = from_task_counts(
        [{"11": 1}] * 2,
        [{"00": 1}] * 2,
        bit_mapping=request["observations"]["bit_mapping"],
        event=request["observations"]["event"],
    )
    result = bound_from_counts(request)
    assert 100 * Fraction(result["statistical_margin"]) == Fraction(expected)
    save = task_plots.save_window_figure

    def check(fig, path, overwrite):
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        ax = fig.axes[-1]
        label = ax.get_yticklabels()[1]
        value = ax.texts[1]
        assert label.get_text() == "Statistical margin"
        assert value.get_text() == expected
        box = value.get_window_extent(renderer)
        assert not box.overlaps(label.get_window_extent(renderer))
        assert ax.bbox.x0 <= box.x0 < box.x1 <= ax.bbox.x1
        save(fig, path, overwrite)

    monkeypatch.setattr(task_plots, "save_window_figure", check)
    plot = tmp_path / "margin.svg"
    task_plots.export_task_plot(result, plot, request=request)
    assert expected in [
        node.text for node in ElementTree.parse(plot).findall(".//{*}text")
    ]


def test_plot_identifies_threshold_conditions(tmp_path, capsys):
    pytest.importorskip("matplotlib")
    for value in (0, 1):
        req = load_template("task-counts")
        req["observations"] = from_task_counts(
            [{"00": 3, "11": 1}],
            [{"00": 1, "11": 3}],
            bit_mapping=req["observations"]["bit_mapping"],
            event={"at_least": 1, "of": [{"bit": k, "equals": value} for k in "ab"]},
        )
        source, plot = tmp_path / "in.json", tmp_path / f"event{value}.svg"
        source.write_text(json.dumps(req))
        assert main(["bound", "counts", str(source), "--plot", str(plot)]) == 0
        labels = ElementTree.parse(plot).findall(".//{http://www.w3.org/2000/svg}text")
        assert f"a = {value} OR b = {value}" in " ".join(
            "".join(e.itertext()) for e in labels
        )


@pytest.mark.parametrize("kind", ["target", "output"])
def test_unresolved_matrix_reason_survives_replay(kind, tmp_path, capsys):
    req, result = _unresolved(kind)
    source, bundle = tmp_path / "in.json", tmp_path / "case.rccbundle"
    source.write_text(json.dumps(req))
    assert main(["cost", "analyze", str(source), "--bundle", str(bundle)]) == 1
    text = capsys.readouterr().out
    assert main(["bundle", "verify", str(bundle)]) == 1
    for view in (
        text,
        capsys.readouterr().out,
        render_workflow_result(result, format="markdown"),
    ):
        report = " ".join(view.lower().split())
        assert f"{kind} density matrix" in report
        assert "correction" in report and "repair budget" in report
        assert "unresolved" in report
        if kind == "output":
            assert "1.5e-10" in report and "1e-10" in report


@pytest.mark.parametrize("op", ["prepare-protocol", "replay"])
def test_json_success_and_text_error(op, tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["bound", op, "--help"])
    assert exc.value.code == 0
    assert "Successful runs write JSON" in " ".join(capsys.readouterr().out.split())
    source = tmp_path / "input.json"
    source.write_text(
        json.dumps(
            load_template("protocol" if op == "prepare-protocol" else "spectrum")
        )
    )
    if op == "replay":
        assert main(["bound", "spectrum", str(source), "--format", "json"]) == 0
        source.write_text(capsys.readouterr().out)
    for extra in ([], ["--format", "text"], ["--format", "json"]):
        assert main(["bound", op, str(source), *extra]) == 0
        assert isinstance(json.loads(capsys.readouterr().out), dict)
    source.write_text("{}")
    assert main(["bound", op, str(source)]) == 2
    error = capsys.readouterr().out
    assert error.startswith(("invalid_input:", "unsupported_contract:"))
    assert main(["bound", op, str(source), "--format", "json"]) == 2
    assert json.loads(capsys.readouterr().out)["schema"] == "rcc-refcert.bound-error"


@pytest.mark.parametrize(
    "name,field",
    [("study", "acquisitions.A.protocol"), ("window", "batches[0].protocol")],
)
def test_single_acquisition_guidance(name, field, tmp_path, capsys):
    args = [name, "prepare-protocol"]
    with pytest.raises(SystemExit):
        main([*args, "--help"])
    assert field in capsys.readouterr().out
    if name == "study":
        request = study_template("cluster")
        protocol = request["acquisitions"]["A"]["protocol"]
    else:
        request = load_workflow_template("pvm-counts")
        protocol = request["batches"][0]["protocol"]
    source = tmp_path / "input.json"
    source.write_text(json.dumps(request))
    assert main([*args, str(source)]) == 2
    assert field in capsys.readouterr().err
    source.write_text(json.dumps(protocol))
    assert main([*args, str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["protocol_sha256"]


def test_long_threshold_figure_points_to_the_archived_event():
    from rcc_refcert.bounds.task_plots import _event_label
    from rcc_refcert.workflows.core import digest

    terms = [{"bit": f"wire_{i}", "equals": 0} for i in range(52)]
    event = {"at_least": 36, "of": terms}
    first = _event_label(event)
    assert "36 of 52" in first and digest(event)[:16] in first
    terms[-1]["equals"] = 1
    assert first != _event_label(event)
    assert digest(event)[:16] in _event_label(event)


def test_nested_condition_preserves_grouping():
    from rcc_refcert.bounds.task_plots import _event_label

    a, b, c, d = ({"bit": k, "equals": 0} for k in "abcd")
    event = {"all_of": [a, {"at_least": 1, "of": [b, {"all_of": [c, d]}]}]}
    assert _event_label(event) == "(a = 0 AND (b = 0 OR (c = 0 AND d = 0)))"


def test_near_tolerance_has_a_different_reason():
    from test_workflow_numerical import numerical_request

    from rcc_refcert.workflows import analyze_cost

    req, _ = numerical_request()
    req["epsilon"] = "0"
    report = " ".join(render_workflow_result(analyze_cost(req)).split())
    assert "numerical comparison threshold" in report
    assert "repair budget" not in report
    assert "tolerance within tolerance" not in report


def test_corrected_bias_uses_the_same_strict_comparison():
    from test_finite_calibration import transfer

    req = load_template("calibrated")
    req["sampling"]["origin"] = "observed_counts"
    margin = bound_from_counts(req)["corrected_margin_lower"]
    req["physical_transfer"] = transfer(req, margin)
    res = bound_from_counts(req)
    assert res["physical_transfer"]["net_margin"] == "0"
    assert "exactly exhausts" in render_record(res)
    req["physical_transfer"]["target_bias_upper"] = str(
        Fraction(margin) - Fraction(1, 10**15)
    )
    res = bound_from_counts(req)
    assert (
        res["physical_transfer"]["decision"]
        == "budget_excluded_under_supplied_evidence"
    )
    report = render_record(res)
    assert "exhausts" not in report and "98.4%" in report


def test_help_examples_run_as_printed(tmp_path, monkeypatch, capsys):
    import shlex

    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit):
        main(["bound", "counts", "--help"])
    commands = [
        s.strip()
        for s in capsys.readouterr().out.splitlines()
        if s.strip().startswith("rcc-refcert ")
    ]
    assert len(commands) == 5
    for command in commands:
        argv, _, out = command.partition(" > ")
        assert main(shlex.split(argv)[1:]) == 0
        report = capsys.readouterr().out
        if out:
            (tmp_path / out).write_text(report)
        elif "counts.json" in command:
            assert "Integer-slot lower bound: 1" in report
        else:
            assert "do not rule out" in report


@pytest.mark.parametrize("timing", ["prospective", "retrospective"])
@pytest.mark.parametrize("blocked", [False, True])
@pytest.mark.parametrize("sufficient", [False, True])
def test_task_coverage_is_independent_of_budget_diagnostics(
    timing, blocked, sufficient
):
    req = load_template("task-counts")
    req["sampling"]["analysis_timing"] = timing
    if sufficient:
        req["budget"]["epsilon"] = "1/2"
    if blocked:
        obs = req["observations"]
        obs["event"]["accepted"] = ["00", "11"]
        for task in obs["tasks"]:
            task["hits"] = sum(task["raw_counts"].get(b, 0) for b in ("00", "11"))
        req["sampling"]["selection_source"] = (
            "Fixed even parity on the two measured bits."
        )
        req["budget"]["reference_floor"] = {
            "independent_lower_bound": "1/2",
            "source": "Even parity on the uniform two-qubit reference.",
        }
    result = bound_from_counts(req)
    prospective = timing == "prospective"
    assert result["joint_coverage_at_least"] == ("9/10" if prospective else None)
    for details in (False, True):
        report = render_record(result, request=req, details=details)
        assert ("every target admits a preparation" in report) == sufficient
        assert ("precludes exclusion with this event" in report) == blocked
        assert ("Joint coverage of the target" in report) == prospective
        assert report.count("Acquisition coverage is unassigned.") == int(
            not prospective
        )


def test_retrospective_allowance_does_not_license_an_exclusion():
    req = two_qubit_control()
    req["sampling"]["analysis_timing"] = "retrospective"
    result = bound_from_counts(req)
    assert Fraction(result["statistical_margin"]) > 0
    report = render_record(result, request=req)
    assert report.count("Acquisition coverage is unassigned.") == 1
    assert "available bias budget" not in report


def test_retrospective_transfer_respects_a_prespecified_event():
    req = two_qubit_control()
    req["sampling"]["analysis_timing"] = "retrospective"
    attach_observed_bias(req)
    result = bound_from_counts(req)
    assert (
        result["physical_transfer"]["decision"] == "acquisition_qualification_required"
    )
    report = render_record(result, request=req)
    assert "retrospective margin cannot exclude" in report
    assert "needs a prospectively selected event" not in report


def test_count_source_keeps_device_identifier_in_report_and_plot(tmp_path):
    pytest.importorskip("matplotlib")
    from rcc_refcert.bounds.task_plots import export_task_plot

    req = two_qubit_control()
    req["acquisition"].update(origin="synthetic_fixture", device="ibm_vigo")
    result = bound_from_counts(req)
    plot = tmp_path / "source.svg"
    export_task_plot(result, plot, request=req)
    for text in (
        render_record(result, request=req),
        " ".join(ElementTree.parse(plot).getroot().itertext()),
    ):
        assert "ibm_vigo" in text and "synthetic counts" in text
        assert "synthetic fixture" not in text


def test_standalone_task_plots_show_provenance_and_small_values(tmp_path):
    pytest.importorskip("matplotlib")
    from rcc_refcert.bounds.task_plots import export_task_plot

    def labels(req, result, name):
        path = tmp_path / f"{name}.svg"
        export_task_plot(result, path, request=req)
        return " ".join(ElementTree.parse(path).getroot().itertext())

    req = load_template("task-counts")
    result = bound_from_counts(req)
    result["statistical_margin"] = str(Fraction(1, 10**400))
    text = labels(req, result, "small")
    assert "+1.000E-398" in text and "Descriptive replay" in text
    req = load_template("calibrated")
    text = labels(req, bound_from_counts(req), "probes")
    assert "synthetic counts" in text and "frozen fixture" not in text
    req = load_template("stratified")
    result = bound_from_counts(req)
    result["contrasts"] = {}
    text = labels(req, result, "points")
    assert "no contrasts specified" in text and "Event response (%)" in text
