"""Certificate admission, archive verification and tiny-correlation controls."""

from copy import deepcopy
from fractions import Fraction

import numpy as np
import pytest

from rcc_refcert.bellman_choi import verify_bellman_choi
from rcc_refcert.examples import (
    make_dephase_bellman_choi_certificate,
    make_dephase_or_halt_model,
    make_multiblock_rectangular_model,
    make_multiblock_reference_potential_certificate,
)
from rcc_refcert.reference_potential import verify_reference_potential
from rcc_refcert.status import CheckOutcome
from rcc_refcert.workflows import (
    StateInput,
    analyze_windows,
    density_series_request,
    diagonal_series_request,
    load_workflow_template,
    render_workflow_result,
    save_workflow_bundle,
    verify_analysis_bundle,
)
from rcc_refcert.workflows.api import producer
from rcc_refcert.workflows.bundles import _write_json_bundle
from rcc_refcert.workflows.core import InputError, digest
from rcc_refcert.workflows.research_bundles import _calculate, _index


@pytest.mark.parametrize(
    "v",
    [
        True,
        np.bool_(True),
        np.array(True),
        np.array(1.0),
        np.array([1.0, 1.0]),
        1j,
        np.complex128(1 + 5j),
        np.complex128(complex(1, float("nan"))),
        "1",
        -1,
        float("inf"),
        float("nan"),
        10**500,
    ],
)
def test_reject_nonreal_or_invalid_coefficients(v):
    model = make_dephase_or_halt_model()
    c = make_dephase_bellman_choi_certificate(model)
    c.constant = v
    assert verify_bellman_choi(model, c).outcome == CheckOutcome.FAIL
    model = make_multiblock_rectangular_model()
    c = make_multiblock_reference_potential_certificate()
    for mapping in (c.a, c.halt_coefficients, c.potential, c.transition_coefficients):
        for key, old in list(mapping.items())[:1]:
            mapping[key] = v
            assert verify_reference_potential(model, c).outcome == CheckOutcome.FAIL
            mapping[key] = old


def reference(weights, density=False):
    opts = {
        "dims": [2, 2],
        "labels": ["A", "B"],
        "windows": [],
        "partition": {"left": ["A"], "right": ["B"]},
        "g_bits": 2,
        "scale_source": "scale",
        "reference_source": "uniform",
        "source": "test",
    }
    if density:
        return density_series_request(
            [np.diag(np.array(weights) / sum(weights))],
            [0],
            reference_density=np.eye(4) / 4,
            **opts,
        )
    return diagonal_series_request([weights], [0], reference_weights=[1] * 4, **opts)


def ordinary(weights):
    r = load_workflow_template("window-state")
    state = StateInput.diagonal(
        [Fraction(i, sum(weights)) for i in weights], (2, 2), ("A", "B")
    )
    r.update(
        states=[{"id": "test", "state": state.as_dict()}],
        windows=[
            {"id": name, "keep": [axis]}
            for name, axis in [
                ("global", "A"),
                ("subsystem: global", "B"),
                ("correlation (A | B)", "A"),
            ]
        ],
        partition={"left": ["A"], "right": ["B"]},
    )
    return r


@pytest.mark.parametrize(
    "field", ["uniform_D_bits", "uniform_Dmax_unsmoothed_bits", "uniform_state_rcc"]
)
@pytest.mark.parametrize("invalid", [0.0, -1e-11])
def test_altered_uniform_rejected(tmp_path, field, invalid):
    w = 2**100
    r = reference([w + 1, w - 1, w - 1, w + 1])
    out = analyze_windows(r)
    region = next(iter(out["unique_states"].values()))["global"]
    assert region[field] > 0
    assert region["uniform_D_bits"] == region["supplied_reference"]["D_bits"]
    assert region["uniform_state_rcc"] == region["uniform_D_bits"] / 2
    region[field] = invalid
    path = tmp_path / "bad.rccbundle"
    with pytest.raises(InputError, match="differs from recalculation"):
        save_workflow_bundle(path, r, out)
    # A modified, internally rehashed archive must also fail at verification.
    for revision in (9, 10):
        _write_json_bundle(
            path,
            r,
            out,
            version=6,
            kind=r["schema"],
            request_digest=digest(r, document=True),
            author=producer(),
            index=_index(r, out, revision),
            overwrite=True,
        )
        assert not verify_analysis_bundle(path)["historical_results_supported"]


def test_revision_nine_density_history(tmp_path):
    w = 2**30
    r = reference([w + 1, w - 1, w - 1, w + 1], True)
    old = _calculate(r, revision=9)
    p = tmp_path / "density.rccbundle"
    _write_json_bundle(
        p,
        r,
        old,
        version=6,
        kind=r["schema"],
        request_digest=digest(r, document=True),
        author=producer(),
        index=_index(r, old, 9),
        overwrite=False,
    )
    checked = verify_analysis_bundle(p)
    assert checked["historical_results_supported"]
    assert checked["historical_result"] == old
    assert (
        next(iter(checked["fresh_result"]["unique_states"].values()))[
            "mutual_information_bits"
        ]
        > 0
    )


def test_window_display_names_unique():
    out = analyze_windows(ordinary([1, 2, 3, 4]))
    report = render_workflow_result(out)
    assert report.count("  subsystem: global: C=") <= 1
    assert "  correlation (A | B): C=" not in report


def test_same_state_near_zero_and_product():
    for n in range(1, 53):
        w = 2**n
        weights = [w + 1, w - 1, w - 1, w + 1]
        exact, numeric = [
            next(iter(analyze_windows(reference(weights, m))["unique_states"].values()))
            for m in [False, True]
        ]
        win = analyze_windows(ordinary(weights))["profiles"][0]
        expected = exact["mutual_information_bits"]
        assert expected > 0
        assert numeric["mutual_information_bits"] == expected
        assert numeric["global"]["uniform_D_bits"] == expected
        assert win["global_quantity"]["entropy_deficit_bits"] == expected
        assert win["partition"]["total_correlation_bits"] == expected
    assert (
        analyze_windows(ordinary([1, 9, 1, 9]))["profiles"][0]["partition"][
            "total_correlation_bits"
        ]
        == 0
    )


def test_nonreal_potential_cannot_bind():
    from rcc_refcert import ReferencePotentialCertificate
    from rcc_refcert.bounds import InputError as BoundInputError
    from rcc_refcert.bounds import load_template, with_reference_certificate
    from rcc_refcert.bounds.terminal_model import build_terminal_model

    model = build_terminal_model()
    key = ("s", "q")
    c = ReferencePotentialCertificate(
        theta={key: model.reference_state.copy()},
        a={key: 1.0},
        transition_coefficients={},
        halt_coefficients={key: 1.0},
        potential={key: np.float64(1)},
    )
    for scalar in (1, 1.0, np.int64(1), np.float32(1), np.float64(1)):
        c.potential[key] = scalar
        assert verify_reference_potential(model, c).outcome == CheckOutcome.PASS
    for v in (np.complex128(1 + 5j), np.complex128(complex(1, np.nan)), np.array(True)):
        c.potential[key] = v
        with pytest.raises(BoundInputError, match="no usable upper constant"):
            with_reference_certificate(
                load_template("spectrum")["task"], model, c, source="coefficient test"
            )


def test_diagonal_roundtrip_zero_and_tiny(tmp_path):
    import csv

    from rcc_refcert.workflows import export_window_files

    for n in (0, 30):
        w = 2**n
        weights = [1, 1, 1, 1] if n == 0 else [w + 1, w - 1, w - 1, w + 1]
        req = reference(weights)
        out = analyze_windows(req)
        path = tmp_path / f"{n}.rccbundle"
        save_workflow_bundle(path, req, out)
        assert verify_analysis_bundle(path)["historical_results_supported"]
        profile = analyze_windows(ordinary(weights))
        csvfile = tmp_path / f"{n}.csv"
        export_window_files(profile, csv_path=csvfile)
        with csvfile.open() as stream:
            row = next(
                r
                for r in csv.DictReader(stream)
                if r["kind"] == "partition_correlation"
            )
        expected = next(iter(out["unique_states"].values()))["mutual_information_bits"]
        assert float(row["correlation_bits"]) == expected
        assert (expected > 0) == (n > 0)
        if n:
            assert "6.25669239e-19" in render_workflow_result(profile)


@pytest.mark.parametrize("n", [0, 1074, 1075, 1076, 1100, 1200])
def test_rare_population_window(n):
    p = Fraction(1, 2**n) if n else Fraction(0)
    r = load_workflow_template("window-state")
    r.update(
        states=[
            {
                "id": "q",
                "state": StateInput.diagonal([1 - p, p], (2,), ("q",)).as_dict(),
            }
        ],
        windows=[],
        partition=None,
    )
    q = analyze_windows(r)["profiles"][0]["global_quantity"]
    assert q["entropy_deficit_bits"] == 1
    assert q["rcc_main_term"] == 0.5
    if n == 1076:
        assert q["entropy_bits"] == float("1.3308185524557751e-321")


def test_representable_information_with_subnormal_reference(tmp_path):
    # Both marginal probabilities are 2**-600. Their product rounds to zero.
    a = 2**200
    weights = [2**800 - 2 * a + 1, a - 1, a - 1, 1]
    exact = ordinary(weights)
    p = [float(Fraction(x, 2**800)) for x in weights]
    numeric = ordinary(weights)
    numeric["states"][0]["state"] = StateInput.numeric(
        np.diag(p), (2, 2), ("A", "B")
    ).as_dict()
    expected = 5.977151204020082e-239
    for r in (exact, numeric):
        partition = analyze_windows(r)["profiles"][0]["partition"]
        assert partition["total_correlation_bits"] == pytest.approx(
            expected, rel=2e-14, abs=0
        )
    r = reference(p, True)
    old = _calculate(r, revision=10)
    assert next(iter(old["unique_states"].values()))["mutual_information_bits"] < 1e-300
    archive = tmp_path / "prior.rccbundle"
    _write_json_bundle(
        archive,
        r,
        old,
        version=6,
        kind=r["schema"],
        request_digest=digest(r, document=True),
        author=producer(),
        index=_index(r, old, 10),
        overwrite=False,
    )
    check = verify_analysis_bundle(archive)
    assert check["historical_results_supported"]
    assert not check["current_result_matches_archive"]
    assert next(iter(check["fresh_result"]["unique_states"].values()))[
        "mutual_information_bits"
    ] == pytest.approx(expected, rel=2e-14, abs=0)


@pytest.mark.parametrize("invalid", [0.0, -1e-11])
def test_strict_diagonal_replay(invalid, tmp_path):
    w = 2**17
    weights = [w + 1, w - 1, w - 1, w + 1]
    for r in (reference(weights, True), ordinary(weights)):
        out = analyze_windows(r)
        if "profiles" in out:
            out["profiles"][0]["partition"]["total_correlation_bits"] = invalid
        else:
            next(iter(out["unique_states"].values()))["mutual_information_bits"] = (
                invalid
            )
        with pytest.raises(InputError, match="differs from recalculation"):
            save_workflow_bundle(tmp_path / "wrong.rccbundle", r, out)


def test_rounded_certificate_bounds_must_be_finite():
    from rcc_refcert import ReferencePotentialCertificate
    from rcc_refcert.bounds.terminal_model import build_terminal_model

    huge = 1.797693134772431e308
    model = make_dephase_or_halt_model()
    c = make_dephase_bellman_choi_certificate(model)
    c.constant = huge
    reports = [verify_bellman_choi(model, c)]
    model = build_terminal_model()
    key = ("s", "q")
    for a, v in [(huge, 1.0), (1.0, huge)]:
        cert = ReferencePotentialCertificate(
            theta={key: model.reference_state.copy()},
            a={key: a},
            transition_coefficients={},
            halt_coefficients={key: 1.0},
            potential={key: v},
        )
        reports.append(verify_reference_potential(model, cert))
    for report in reports:
        assert report.outcome == CheckOutcome.INCONCLUSIVE
        assert report.constant is None
        assert report.constant_error_bound is None


def test_window_replay_before_scaled_terms(tmp_path):
    from rcc_refcert.bundle_cli import render_bundle_report
    from rcc_refcert.workflows.windows import _analyze_windows

    a = 2**200
    r = ordinary([2**800 - 2 * a + 1, a - 1, a - 1, 1])
    for revision in (10, None):
        mislabeled = analyze_windows(r)
        if revision is None:
            del mislabeled["diagonal_calculator_revision"]
        else:
            mislabeled["diagonal_calculator_revision"] = revision
        output = tmp_path / "mislabeled.rccbundle"
        with pytest.raises(InputError, match="revision"):
            save_workflow_bundle(output, r, mislabeled)
        assert not output.exists()
    old = _analyze_windows(r, limits=None, revision=10)
    del old["diagonal_calculator_revision"]
    path = tmp_path / "old-window.rccbundle"
    _write_json_bundle(
        path,
        {"original": r, "effective": old["effective_request"]},
        old,
        version=2,
        kind=old["kind"],
        request_digest=digest(old["effective_request"]),
        author=old["producer"],
        overwrite=False,
    )
    checked = verify_analysis_bundle(path)
    assert checked["historical_results_supported"]
    assert checked["historical_result"] == old
    assert checked["same_version_replay"]["status"] == "match"
    assert not checked["current_result_matches_archive"]
    assert "gives different values" in render_bundle_report(checked)


def test_overflow_on_zero_potential_cannot_certify_a_constant():
    import sys

    from rcc_refcert import Action, FiniteControlModel, ReferencePotentialCertificate

    loop, halt = ("s0", "q"), ("s1", "q")
    identity = (np.eye(2),)
    p, delta = 1e-8, 9e-16
    sigma = np.diag([1 - p, p])
    model = FiniteControlModel(
        syntax_states=("s0", "s1"),
        control_dims={"q": 2},
        actions_by_syntax={
            "s0": (Action("loop", "0", "s0", {("q", "q"): identity}),),
            "s1": (Action("halt", "0", None, halt_kraus={"q": identity}),),
        },
        start_syntax="s1",
        initial_blocks={"q": np.diag([1 - p - delta, p + delta])},
        output_dim=2,
        reference_state=sigma,
    )
    # Only the halt branch contributes. Its second component requires C > 1/2.
    h = np.array([[1, 1], [1, -1]]) / np.sqrt(2)
    small = 2.0**-46
    cert = ReferencePotentialCertificate(
        theta={loop: h @ np.diag([1 - small, small]) @ h, halt: sigma},
        a={loop: sys.float_info.max, halt: 1.0},
        transition_coefficients={(loop, loop): 0.5},
        halt_coefficients={loop: 0.0, halt: 0.5},
        potential={loop: 0.0, halt: 0.5},
    )
    report = verify_reference_potential(model, cert, tol=1e-15)
    assert report.outcome == CheckOutcome.INCONCLUSIVE
    assert report.constant is None
    assert report.constant_error_bound is None


def test_overflow_in_certificate_corrections_is_inconclusive():
    from rcc_refcert import (
        Action,
        BellmanChoiCertificate,
        FiniteControlModel,
        ReferencePotentialCertificate,
    )

    key = ("s", "q")
    sigma = np.eye(2) / 2
    model = FiniteControlModel(
        syntax_states=("s",),
        control_dims={"q": 2},
        actions_by_syntax={
            "s": (Action("halt", "0", None, halt_kraus={"q": (np.eye(2),)}),)
        },
        start_syntax="s",
        initial_blocks={"q": np.diag([1.0, 0.0])},
        output_dim=2,
        reference_state=sigma,
    )
    envelope = np.diag([2.0, 2.0, 2.0, np.finfo(float).max])
    choi = BellmanChoiCertificate(choi_envelopes={key: envelope}, constant=8.0)
    potential = ReferencePotentialCertificate(
        theta={key: sigma},
        a={key: 1.0},
        transition_coefficients={},
        halt_coefficients={key: 9e307},
        potential={key: 9e307},
    )
    with np.errstate(over="raise", invalid="raise"):
        first = verify_bellman_choi(model, choi)
        model.initial_blocks["q"] = sigma
        second = verify_reference_potential(model, potential)
    for report in (first, second):
        assert report.outcome == CheckOutcome.INCONCLUSIVE
        assert report.constant is None
        assert report.constant_error_bound is None


def test_large_finite_diagonal_preserves_psd_deficit(monkeypatch):
    import math

    from rcc_refcert.certificate_error import psd_deficit
    from rcc_refcert.quantum import hermitian_part

    matrix = np.diag([0.95e308, -100.0]).astype(complex)
    with np.errstate(over="raise", invalid="raise"):
        assert np.array_equal(hermitian_part(matrix), matrix)
        deficit = psd_deficit(matrix, 1e308)
    assert math.isfinite(deficit) and deficit >= 100
    assert psd_deficit(matrix, math.inf) == math.inf
    monkeypatch.setattr(np.linalg, "eigvalsh", lambda _: np.array([math.nan]))
    assert psd_deficit(matrix, 1e308) == math.inf


def test_cost_bundle_checks_diagonal_windows_and_replays_old_revision(tmp_path):
    from rcc_refcert.workflows import analyze_cost
    from rcc_refcert.workflows.windows import _analyze_windows

    req = load_workflow_template("cyclic-reset")
    req["model"]["parameters"].update(qubits=2, p="50000001/100000000")
    req.update(trajectory=True, windows={"windows": [{"id": "q1", "keep": ["q1"]}]})
    result = analyze_cost(req)
    path = tmp_path / "cost.rccbundle"

    def verify_record():
        effective = result["effective_request"]
        _write_json_bundle(
            path,
            {"original": req, "effective": effective},
            result,
            version=2,
            kind=result["kind"],
            request_digest=digest(effective),
            author=result["producer"],
            overwrite=True,
        )
        return verify_analysis_bundle(path)

    window_request = result["windows"]["effective_request"]
    old = _analyze_windows(window_request, limits=None, revision=10)
    del old["diagonal_calculator_revision"]
    for window in (result["windows"], old):
        result["windows"] = window
        valid = verify_record()
        assert valid["historical_results_supported"]
        if window is old:
            assert valid["calculator_revision"] == 10
            assert valid["current_calculator_revision"] == 11
            assert (
                valid["fresh_result"]["windows"]["diagonal_calculator_revision"] == 11
            )
            assert valid["same_version_replay"]["status"] == "match"
        reading = window["profiles"][5]["windows"][0]
        assert 0 < reading["entropy_deficit_bits"] < 1e-10
        reading.update(entropy_deficit_bits=0.0, rcc_main_term=0.0)
        with pytest.raises(InputError, match="diagonal window result differs"):
            save_workflow_bundle(path, req, result, overwrite=True)
        checked = verify_record()
        assert checked["fresh_verification"]["outcome"] == "pass"
        assert not checked["historical_results_supported"]
        if window is old:
            assert not checked["current_result_matches_archive"]


@pytest.mark.parametrize("window", [False, True])
def test_dense_reference_roundoff_requires_resolved_divergence(tmp_path, window):
    from rcc_refcert.workflows.research_bundles import render_bundle_summary

    h = np.array([[1, 1], [1, -1]]) / np.sqrt(2)

    def rotated(p):
        return h @ np.diag([1 - p, p]) @ h

    for p, q, field, estimate in (
        (1e-8, 6e-8, "D_bits", "D_roundoff_estimate_bits"),
        (1e-5, 1e-5 - 1.3e-10, "Dmax_unsmoothed_bits", "Dmax_roundoff_estimate_bits"),
    ):

        def embed(state):
            return np.kron(state, np.eye(2) / 2) if window else state

        req = density_series_request(
            [embed(rotated(q))],
            [0],
            reference_density=embed(rotated(p)),
            dims=[2, 2] if window else [2],
            labels=["q", "r"] if window else ["q"],
            windows=[{"id": "w", "keep": ["q"]}] if window else [],
            partition=None,
            g_bits=1,
            scale_source="unit",
            source="test",
            reference_source="test",
        )
        result = analyze_windows(req)
        expected = deepcopy(result)
        state = next(iter(result["unique_states"].values()))
        refs = result["reference_diagnostics"]
        region = state["windows"]["w"] if window else state["global"]
        reading = region["supplied_reference"]
        value = reading[field]
        error = (refs["windows"]["w"] if window else refs["global"])[estimate]
        assert error < value < 2 * error
        path = tmp_path / "dense.rccbundle"
        for saved in (
            value,
            value + error / 4,
            error,
            error / 4,
            1e-20,
            0.0,
            -error / 4,
        ):
            reading[field] = saved
            _write_json_bundle(
                path,
                req,
                result,
                version=6,
                kind=req["schema"],
                request_digest=digest(req, document=True),
                author=producer(),
                index=_index(req, result),
                overwrite=True,
            )
            checked = verify_analysis_bundle(path)
            supported = saved > error
            assert checked["historical_results_supported"] is supported
            assert checked["fresh_result"] == expected
            assert checked["historical_result"] == result
            assert checked["fresh_verification"]["outcome"] == (
                "pass" if supported else "mismatch"
            )
            assert (
                "reproduced the archived result" in render_bundle_summary(checked)
            ) is supported


def test_dense_reference_precision_by_revision(tmp_path):
    # The two densities are close enough for cancellation to dominate D.
    sigma = np.eye(2) / 2
    delta = 2**-49
    req = density_series_request(
        [sigma + np.diag([delta, -delta]), sigma],
        [0, 1],
        reference_density=sigma,
        dims=[2],
        labels=["q"],
        windows=[],
        partition=None,
        g_bits=1,
        scale_source="unit",
        source="test",
        reference_source="test",
    )
    path = tmp_path / "precision.rccbundle"

    def verify():
        _write_json_bundle(
            path,
            req,
            result,
            version=6,
            kind=req["schema"],
            request_digest=digest(req, document=True),
            author=producer(),
            index=_index(req, result, revision),
            overwrite=True,
        )
        return verify_analysis_bundle(path)["historical_results_supported"]

    for revision in (5, 6, 9, 10, 11):
        result = _calculate(req, revision=revision)
        first, identical = [
            result["unique_states"][frame["state"]]["global"]["supplied_reference"]
            for frame in result["frames"]
        ]
        assert identical["D_bits"] == identical["Dmax_unsmoothed_bits"] == 0
        assert verify()
        if revision == 5:
            assert first["D_bits"] is not None
            continue
        assert first["D_bits"] is None
        # Above roundoff, but exactly at the cancellation threshold.
        guard = 16 * 2.0**-52
        assert (
            result["reference_diagnostics"]["global"]["Dmax_roundoff_estimate_bits"]
            < guard
            < first["Dmax_unsmoothed_bits"]
        )
        first["Dmax_unsmoothed_bits"] = guard
        assert not verify()
