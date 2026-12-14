"""Independent identities for the signed uniform-to-supplied transfer defect."""

import csv
import math
from copy import deepcopy
from decimal import DivisionByZero, Inexact, localcontext

import pytest

from rcc_refcert.bundle import verify_analysis_bundle
from rcc_refcert.workflows import (
    analyze_windows,
    diagonal_series_request,
    export_window_files,
    save_workflow_bundle,
)
from rcc_refcert.workflows.api import producer
from rcc_refcert.workflows.bundles import _write_json_bundle
from rcc_refcert.workflows.core import InputError, digest
from rcc_refcert.workflows.reference_replay import comparable_reference_history
from rcc_refcert.workflows.research_bundles import _calculate, _index, _same


def series(targets, reference):
    return diagonal_series_request(
        targets,
        list(range(len(targets))),
        reference_weights=reference,
        dims=[len(reference)],
        labels=["system"],
        windows=[],
        partition=None,
        g_bits=1,
        scale_source="unit",
        source="integer targets",
        reference_source="integer reference",
    )


def triplet(n):
    return series(
        [[2 * n, n - s, 10 * n + s, n] for s in (-1, 0, 1)],
        [n, 3 * n, 9 * n, n],
    )


def frame(result, index=0):
    return result["unique_states"][result["frames"][index]["state"]]["global"]


@pytest.mark.parametrize("k", [1, 32, 60, 180, 240])
def test_signed_triplet_and_export(k, tmp_path):
    n = 2**k
    request = triplet(n)
    result = analyze_windows(request)
    values = [frame(result, i)["transfer_defect_bits"] for i in range(3)]
    # log(1) - 2 log(3) + log(9) vanishes identically.
    step = math.log2(3) / (14 * n)
    assert values == pytest.approx([-step, 0.0, step], abs=0, rel=1e-15)
    assert frame(result, 1)["transfer_defect_bits"] == 0
    file = tmp_path / "readings.csv"
    export_window_files(result, csv_path=file)
    with file.open() as stream:
        rows = list(csv.DictReader(stream))
    assert [float(r["transfer_defect_bits"]) for r in rows] == values
    assert all(r["transfer_defect_status"] == "finite_numeric" for r in rows)
    bundle = tmp_path / "results.rccbundle"
    save_workflow_bundle(bundle, request, result)
    assert verify_analysis_bundle(bundle)["fresh_result"] == result


@pytest.mark.parametrize("k", [53, 54, 60, 100, 180, 240])
def test_swapped_weights_have_opposite_kl(k):
    n = 2**k
    result = analyze_windows(
        series([[n + 1, n, 3 * n, 3 * n - 1]], [n, n + 1, 3 * n, 3 * n - 1])
    )
    g = frame(result)
    expected = -math.log1p(1 / n) / (8 * n * math.log(2))
    assert g["transfer_defect_bits"] == pytest.approx(expected, abs=0, rel=1e-15)
    assert g["transfer_defect_bits"] == pytest.approx(
        -g["supplied_reference"]["D_bits"], abs=0, rel=1e-14
    )


def test_multiplicative_identity_and_decimal_context():
    # 2 * 15 == 3 * 10, with nonuniform weights, zeros and unequal totals.
    request = series([[9, 48, 6, 27, 0]], [2, 15, 3, 10, 0])
    with localcontext() as ctx:
        ctx.prec = 5
        ctx.traps[Inexact] = ctx.traps[DivisionByZero] = True
        assert frame(analyze_windows(request))["transfer_defect_bits"] == 0
        assert frame(analyze_windows(triplet(2**60)))["transfer_defect_bits"] < 0


@pytest.mark.parametrize("scale", [0, -1])
def test_zero_or_reversed_defect_fails_save_and_reconciliation(scale, tmp_path):
    request = triplet(2**32)
    result = analyze_windows(request)
    other = deepcopy(result)
    frame(other)["transfer_defect_bits"] *= scale
    with pytest.raises(InputError, match="differs"):
        save_workflow_bundle(tmp_path / "wrong.rccbundle", request, other)
    # Exercise the additional round-off reconciliation used for dense data.
    for record in (other, result):
        record["reference_diagnostics"]["global"]["D_roundoff_estimate_bits"] = 1e-8
    assert not _same(comparable_reference_history(other, result), result)


def test_revision_seven_replays_original_and_reports_changed_result(tmp_path):
    req = triplet(2**60)
    old = _calculate(req, revision=7)
    path = tmp_path / "old.rccbundle"
    _write_json_bundle(
        path,
        req,
        old,
        version=6,
        kind=req["schema"],
        request_digest=digest(req, document=True),
        author=producer(),
        index=_index(req, old, 7),
        overwrite=False,
    )
    checked = verify_analysis_bundle(path)
    assert checked["historical_results_supported"]
    assert checked["historical_result"] == old
    assert checked["calculator_revision"] == 7
    assert checked["current_calculator_revision"] == 10
    assert not checked["current_result_matches_archive"]
    assert frame(checked["fresh_result"])["transfer_defect_bits"] < 0


def test_precision_limit_leaves_value_empty_and_status_visible(tmp_path, monkeypatch):
    from rcc_refcert.workflows import reference_diagonal, render_workflow_result

    monkeypatch.setattr(reference_diagonal, "_PRECISIONS", (4,))
    request = series([[3, 4, 5]], [2, 3, 5])
    result = analyze_windows(request)
    assert result["analysis_state"] == "partial"
    assert frame(result)["supplied_reference"]["status"] == "finite_numeric"
    assert frame(result)["transfer_defect_bits"] is None
    assert frame(result)["transfer_defect_status"] == "numerical_unresolved"
    assert "δ = unresolved" in render_workflow_result(result, details=True)
    path = tmp_path / "partial.csv"
    export_window_files(result, csv_path=path)
    with path.open() as stream:
        row = next(csv.DictReader(stream))
    assert row["transfer_defect_status"] == "numerical_unresolved"
    assert row["transfer_defect_bits"] == ""


def test_exact_dyadic_midpoint():
    # Halfway between the two binary64 values around 1/4 on the upper side.
    n = 2**55
    # Q=(1,2)/3, p2=2/3 + 1/4 + 2^-55
    g = frame(analyze_windows(series([[n // 4 - 3, 11 * n // 4 + 3]], [1, 2])))
    assert g["transfer_defect_bits"] == 0.25


def test_defect_in_a_marginal_with_nonuniform_reference():
    n = 2**60
    request = diagonal_series_request(
        [[2 * n, 0, n + 1, 0, 10 * n - 1, 0, n, 0]],
        [0],
        reference_weights=[n, 0, 3 * n, 0, 9 * n, 0, n, 0],
        dims=[4, 2],
        labels=["a", "b"],
        windows=[{"id": "system", "keep": ["a"]}],
        partition=None,
        g_bits=1,
        scale_source="unit",
        source="target",
        reference_source="integer reference",
    )
    result = analyze_windows(request)
    region = result["unique_states"][result["frames"][0]["state"]]["windows"]["system"]
    assert region["transfer_defect_bits"] == pytest.approx(
        -math.log2(3) / (14 * n), abs=0, rel=1e-15
    )
