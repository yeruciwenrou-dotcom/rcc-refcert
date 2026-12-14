import csv

import numpy as np
import pytest

from rcc_refcert.workflows import (
    analyze_windows,
    density_series_request,
    diagonal_series_request,
    export_window_files,
    reference_series_from_npz,
    save_workflow_bundle,
    verify_analysis_bundle,
)
from rcc_refcert.workflows.core import InputError


def settings(n=2):
    labels = list("abcd"[:n])
    return {
        "dims": [2] * n,
        "labels": labels,
        "windows": [{"id": "last", "keep": labels[-1:]}],
        "partition": {"left": labels[:-1], "right": labels[-1:]},
        "g_bits": 2,
        "scale_source": "uniform comparison",
        "reference_source": "test reference",
        "source": "analytic targets",
    }


def test_reusing_mixed_reference_and_npz(tmp_path):
    rho = np.diag([0.5, 0, 0, 0.5])
    states = [rho, np.eye(4) / 4]
    sigma = np.diag([0.4, 0.1, 0.1, 0.4])
    req = density_series_request(states, [0, 1], reference_density=sigma, **settings())
    out = analyze_windows(req)
    correlated, uniform = [out["unique_states"][f["state"]] for f in out["frames"]]
    assert correlated["mutual_information_bits"] == pytest.approx(1)
    assert uniform["mutual_information_bits"] == pytest.approx(0)
    assert correlated["global"]["supplied_reference"]["D_bits"] == pytest.approx(
        np.log2(1.25)
    )
    assert uniform["global"]["supplied_reference"][
        "Dmax_unsmoothed_bits"
    ] == pytest.approx(np.log2(2.5))
    np.savez(tmp_path / "a.npz", samples=states, t=[0, 1], sigma=sigma)
    imported = reference_series_from_npz(
        tmp_path / "a.npz",
        density_array="samples",
        coordinate_array="t",
        reference_array="sigma",
        **settings(),
    )
    assert {k: v for k, v in imported.items() if k != "npz_sha256"} == req
    bundle = tmp_path / "mixed.rccbundle"
    save_workflow_bundle(bundle, req, out)
    assert verify_analysis_bundle(bundle)["historical_results_supported"]


def test_nested_support_and_strict_infinity(tmp_path):
    ref = [1] * 4 + [0] * 12
    states = [ref, [1] + [0] * 15, [0] * 15 + [1]]
    req = diagonal_series_request(
        states, [0, 1, 2], reference_weights=ref, **settings(4)
    )
    out = analyze_windows(req)
    rows = [out["unique_states"][f["state"]] for f in out["frames"]]
    assert out["analysis_state"] == "completed"
    for row, d in zip(rows[:2], [0, 2]):
        g = row["global"]
        assert (
            g["reference_charge_bits"],
            g["transfer_defect_bits"],
            g["supplied_reference"]["D_bits"],
        ) == (2, 0, d)
        assert g["entropy_bits"] + d + 2 == 4
        assert g["analytic_allocation"]["supplied_D_bits"] == d
    off = rows[2]["global"]
    assert off["supplied_reference"]["status"] == "positive_infinity"
    assert off["transfer_defect_status"] == "negative_infinity"
    assert off["analytic_allocation"] is None
    assert rows[2]["windows"]["last"]["supplied_reference"]["D_bits"] == 1
    export_window_files(out, csv_path=tmp_path / "exact.csv")
    with (tmp_path / "exact.csv").open() as stream:
        exported = list(csv.DictReader(stream))
    assert exported[-2]["supplied_D_bits"] == "+inf"
    assert exported[-2]["transfer_defect_bits"] == "-inf"
    assert exported[-2]["transfer_defect_status"] == "negative_infinity"
    bundle = tmp_path / "exact.rccbundle"
    save_workflow_bundle(bundle, req, out)
    assert verify_analysis_bundle(bundle)["historical_results_supported"]


def test_singular_float_matrix_and_resolved_window():
    rho = np.diag([0.0, 0.0, 0.0, 1.0])
    ref = np.diag([0.5, 0.5, 0.0, 0.0])
    req = density_series_request([rho], [0], reference_density=ref, **settings())
    out = analyze_windows(req)
    row = out["unique_states"][out["frames"][0]["state"]]
    assert out["analysis_state"] == "partial"
    assert row["global"]["transfer_defect_status"] == "numerical_unresolved"
    assert row["windows"]["last"]["supplied_reference"]["D_bits"] == pytest.approx(1)


@pytest.mark.parametrize(
    "bad", [[False, 1, 0, 0], [-1, 2, 0, 0], [0] * 4, [1, 2], [0.5, 0.5, 0, 0]]
)
def test_exact_inputs_must_establish_support(bad):
    with pytest.raises(InputError, match="weights"):
        diagonal_series_request([bad], [0], reference_weights=[1] * 4, **settings())


def test_complex_density_matches_ghz_ket_and_self_reference():
    from rcc_refcert.workflows import reference_series_request

    ghz = np.zeros(8, dtype=complex)
    ghz[0], ghz[-1] = 2**-0.5, 1j * 2**-0.5
    rho = np.outer(ghz, ghz.conj())
    sigma = 0.6 * rho + 0.4 * np.eye(8) / 8
    conf = settings(3)
    mixed = analyze_windows(
        density_series_request([rho, sigma], [0, 1], reference_density=sigma, **conf)
    )
    pure = analyze_windows(
        reference_series_request([ghz], [0], reference_density=sigma, **conf)
    )
    same, equal = [mixed["unique_states"][f["state"]] for f in mixed["frames"]]
    ket = pure["unique_states"][pure["frames"][0]["state"]]
    for section in (lambda s: s["global"], lambda s: s["windows"]["last"]):
        for field in ("D_bits", "Dmax_unsmoothed_bits"):
            assert section(same)["supplied_reference"][field] == pytest.approx(
                section(ket)["supplied_reference"][field], abs=1e-12
            )
            assert section(equal)["supplied_reference"][field] == pytest.approx(
                0, abs=1e-12
            )
        assert section(equal)["transfer_defect_bits"] == pytest.approx(0, abs=1e-12)
    assert same["mutual_information_bits"] == pytest.approx(2)


def test_density_npz_rejects_ambiguous_input(tmp_path):
    with pytest.raises(InputError, match="exactly one"):
        reference_series_from_npz(
            tmp_path / "unused",
            ket_array="v",
            density_array="r",
            coordinate_array="t",
            reference_array="s",
            **settings(),
        )


@pytest.mark.parametrize("power", [53, 200])
def test_diagonal_nearly_equal_weights(power, tmp_path):
    from math import log, log1p

    from rcc_refcert.workflows import render_workflow_result

    n = 2**power
    options = dict(settings(1), partition=None)
    for a, b in (([n + 1, n], [n, n + 1]), ([n, n + 1], [n + 1, n])):
        req = diagonal_series_request([a, b], [0, 1], reference_weights=b, **options)
        out = analyze_windows(req)
        other, same = [
            out["unique_states"][f["state"]]["global"]["supplied_reference"]
            for f in out["frames"]
        ]
        dmax = log1p(1 / n) / log(2)
        assert other["D_bits"] == pytest.approx(dmax / (2 * n + 1), abs=0, rel=1e-14)
        assert other["Dmax_unsmoothed_bits"] == pytest.approx(dmax, abs=0, rel=1e-14)
        assert same["D_bits"] == same["Dmax_unsmoothed_bits"] == 0
        assert f"{other['D_bits']:.6g}" in render_workflow_result(out)
        archive = tmp_path / "near.rccbundle"
        save_workflow_bundle(archive, req, out, overwrite=True)
        assert verify_analysis_bundle(archive)["fresh_result"] == out
        other["D_bits"] = 0.0
        with pytest.raises(ValueError, match="differs from recalculation"):
            save_workflow_bundle(archive, req, out, overwrite=True)


def test_nearly_equal_noncommuting_densities(tmp_path):
    from rcc_refcert.workflows import render_workflow_result

    sigma = np.diag([0.75, 0.25])
    states = [sigma + np.array([[0, e], [e, 0]]) for e in (1e-17, 1e-8, 0.05)]
    req = density_series_request(
        [sigma, *states],
        list(range(4)),
        reference_density=sigma,
        **dict(settings(1), partition=None),
    )
    out = analyze_windows(req)
    same, close, partial, distinct = [
        out["unique_states"][f["state"]]["global"]["supplied_reference"]
        for f in out["frames"]
    ]
    assert same["D_bits"] == same["Dmax_unsmoothed_bits"] == 0
    assert close["D_bits"] is close["Dmax_unsmoothed_bits"] is None
    assert partial["D_bits"] is None and partial["Dmax_unsmoothed_bits"] > 0
    assert distinct["D_bits"] > 0 and distinct["Dmax_unsmoothed_bits"] > 0
    assert "unresolved" in render_workflow_result(out, details=True)
    archive = tmp_path / "near.rccbundle"
    save_workflow_bundle(archive, req, out)
    assert verify_analysis_bundle(archive)["fresh_result"] == out


@pytest.mark.parametrize("weights", [[2**53 + 1, 2**53], [2**28 + 1, 2**28, 2**28]])
def test_uniform_diagonal_retains_small_rcc_and_archive_history(weights, tmp_path):
    from rcc_refcert.workflows.api import producer
    from rcc_refcert.workflows.bundles import _write_json_bundle
    from rcc_refcert.workflows.core import digest
    from rcc_refcert.workflows.research_bundles import _calculate, _index

    dimension = len(weights)
    request = diagonal_series_request(
        [weights],
        [0],
        dims=[dimension],
        labels=["site"],
        windows=[],
        partition=None,
        g_bits=1,
        scale_source="unit",
        reference_source="uniform",
        source="target",
        reference_weights=[1] * dimension,
    )
    result = analyze_windows(request)
    region = next(iter(result["unique_states"].values()))["global"]
    assert region["uniform_state_rcc"] == region["supplied_reference"]["D_bits"] > 0
    assert (
        region["uniform_Dmax_unsmoothed_bits"]
        == region["supplied_reference"]["Dmax_unsmoothed_bits"]
        > 0
    )
    assert region["reference_charge_bits"] == region["transfer_defect_bits"] == 0
    for revision in (5, 6, 7):
        old = _calculate(request, revision=revision)
        path = tmp_path / f"revision-{revision}.rccbundle"
        _write_json_bundle(
            path,
            request,
            old,
            version=6,
            kind=request["schema"],
            request_digest=digest(request, document=True),
            author=producer(),
            index=_index(request, old, revision),
            overwrite=False,
        )
        report = verify_analysis_bundle(path)
        assert report["historical_results_supported"]
        assert report["fresh_result"] == result
        assert report["calculator_revision"] == revision
        assert report["current_calculator_revision"] == 8
