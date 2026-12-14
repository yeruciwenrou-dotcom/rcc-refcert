"""Certificate admission, archive verification and tiny-correlation controls."""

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
