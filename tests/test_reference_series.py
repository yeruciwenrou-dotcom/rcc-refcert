import hashlib
import json
from copy import deepcopy

import numpy as np
import pytest

from rcc_refcert.bundle import inspect_analysis_bundle, verify_analysis_bundle
from rcc_refcert.cli import main
from rcc_refcert.workflows import (
    analyze_windows,
    reference_series_from_npz,
    reference_series_request,
    save_workflow_bundle,
)
from rcc_refcert.workflows.bundles import _write_json_bundle
from rcc_refcert.workflows.core import InputError, digest
from rcc_refcert.workflows.research_bundles import _index


@pytest.fixture
def settings():
    return {
        "dims": [2, 2],
        "labels": ["a", "b"],
        "windows": [{"id": "one", "keep": ["a"]}],
        "partition": {"left": ["a"], "right": ["b"]},
        "g_bits": 2,
        "source": "analytic product and Bell pair",
        "reference_source": "explicit diagonal reference",
        "scale_source": "declared two bits per state-side unit",
    }


def arrays():
    return (
        np.array([[1.0, 0, 0, 0], [2**-0.5, 0, 0, 2**-0.5]]),
        np.arange(2),
        np.diag([0.4, 0.3, 0.2, 0.1]),
    )


def test_series_from_npz_and_replay(tmp_path, settings, monkeypatch):
    v, t, s = arrays()
    infile = tmp_path / "states.npz"
    np.savez_compressed(infile, states=v, time=t, sigma=s)
    options = dict(
        **settings, ket_array="states", coordinate_array="time", reference_array="sigma"
    )
    request = reference_series_from_npz(
        infile,
        expected_sha256=hashlib.sha256(infile.read_bytes()).hexdigest(),
        **options,
    )
    equivalent = reference_series_request(v, t, reference_density=s, **settings)
    assert {k: v for k, v in request.items() if k != "npz_sha256"} == equivalent
    result = analyze_windows(request)
    first, second = [result["unique_states"][f["state"]] for f in result["frames"]]
    assert first["global"]["uniform_state_rcc"] == 1
    assert first["windows"]["one"]["supplied_reference"]["D_bits"] == pytest.approx(
        -np.log2(0.7)
    )
    assert first["mutual_information_bits"] == 0
    assert second["mutual_information_bits"] == pytest.approx(2)
    assert second["windows"]["one"]["uniform_state_rcc"] == pytest.approx(0)
    assert second["global"]["supplied_reference"]["D_bits"] == pytest.approx(
        -np.log2(0.4 * 0.1) / 2
    )
    assert second["global"]["supplied_reference"][
        "Dmax_unsmoothed_bits"
    ] == pytest.approx(np.log2((1 / 0.4 + 1 / 0.1) / 2))
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(options))
    import io
    from contextlib import redirect_stdout

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        assert main(["window", "import-series", str(infile), str(spec)]) == 0
    assert json.loads(buffer.getvalue()) == request
    bundle = tmp_path / "receipt.rccbundle"
    save_workflow_bundle(bundle, request, result)
    original = bundle.read_bytes()
    wrong = deepcopy(result)
    wrong["g_bits"] += 1e-12
    with pytest.raises(InputError, match="differs"):
        save_workflow_bundle(bundle, request, wrong, overwrite=True)
    assert bundle.read_bytes() == original
    infile.unlink()
    monkeypatch.chdir(tmp_path.parent)
    assert inspect_analysis_bundle(bundle)["recomputed"] is False
    assert verify_analysis_bundle(bundle)["historical_results_supported"]
    # An internally consistent archive with a changed result must fail independent replay.
    _write_json_bundle(
        bundle,
        request,
        wrong,
        version=6,
        kind=request["schema"],
        request_digest=digest(request),
        author=inspect_analysis_bundle(bundle)["producer"],
        index=_index(request, wrong),
        overwrite=True,
    )
    assert verify_analysis_bundle(bundle)["fresh_verification"]["outcome"] == "mismatch"


def test_unresolved_reference_keeps_uniform_result(tmp_path, settings):
    v, t, _ = arrays()
    req = reference_series_request(
        v, t, reference_density=np.diag([1, 0, 0, 0]), **settings
    )
    result = analyze_windows(req)
    assert result["analysis_state"] == "partial"
    for frame in result["frames"]:
        row = result["unique_states"][frame["state"]]
        assert row["global"]["uniform_state_rcc"] == 1
        expected = 0 if frame["coordinate"] == 0 else None
        assert row["global"]["supplied_reference"]["D_bits"] == expected
    path = tmp_path / "partial.json"
    path.write_text(json.dumps(req))
    bundle = tmp_path / "partial.rccbundle"
    assert main(["window", "analyze", str(path), "--bundle", str(bundle)]) == 0
    assert verify_analysis_bundle(bundle)["historical_results_supported"]


@pytest.mark.parametrize(
    "problem", ["object", "shape", "missing", "digest", "coordinate"]
)
def test_npz_rejects_invalid_inputs(tmp_path, settings, problem):
    v, t, s = arrays()
    if problem == "object":
        v = v.astype(object)
    if problem == "shape":
        v = v.T
    if problem == "coordinate":
        t = np.array([0.0, np.nan])
    infile = tmp_path / "test.npz"
    np.savez(infile, states=v, time=t, sigma=s)
    with pytest.raises(InputError):
        reference_series_from_npz(
            infile,
            ket_array="absent" if problem == "missing" else "states",
            coordinate_array="time",
            reference_array="sigma",
            expected_sha256="0" * 64 if problem == "digest" else None,
            **settings,
        )


def test_reference_charge_defect_and_legacy_replay(settings, tmp_path):
    v, t, sigma = arrays()
    req = reference_series_request(v, t, reference_density=sigma, **settings)
    out = analyze_windows(req)
    row = out["unique_states"][out["frames"][0]["state"]]
    charge = 2 + np.dot(np.diag(sigma), np.log2(np.diag(sigma)))
    assert row["global"]["reference_charge_bits"] == pytest.approx(charge)
    assert row["global"]["transfer_defect_bits"] == pytest.approx(
        2 + np.log2(0.4) - charge
    )
    legacy = dict(req, schema_version=1)
    old = analyze_windows(legacy)
    assert (
        "reference_charge_bits"
        not in old["unique_states"][old["frames"][0]["state"]]["global"]
    )
    archive = tmp_path / "old.rccbundle"
    save_workflow_bundle(archive, legacy, old)
    assert verify_analysis_bundle(archive)["fresh_result"] == old


def test_uniform_reference_and_singular_charge(settings):
    v, t, _ = arrays()
    req = reference_series_request(v, t, reference_density=np.eye(4) / 4, **settings)
    for row in analyze_windows(req)["unique_states"].values():
        for region in [row["global"], row["windows"]["one"]]:
            assert region["reference_charge_bits"] == pytest.approx(0, abs=1e-14)
            assert region["transfer_defect_bits"] == pytest.approx(0, abs=1e-14)
    singular = reference_series_request(
        v, t, reference_density=np.diag([1.0, 0, 0, 0]), **settings
    )
    result = analyze_windows(singular)
    for frame in result["frames"]:
        row = result["unique_states"][frame["state"]]
        assert row["global"]["reference_charge_bits"] == pytest.approx(2)
        assert row["global"]["transfer_defect_bits"] == (
            0 if frame["coordinate"] == 0 else None
        )


def test_csv_and_figure_use_saved_science(tmp_path, settings):
    import csv

    from rcc_refcert.workflows import export_window_files

    v, t, sigma = arrays()
    req = reference_series_request(v, t, reference_density=sigma, **settings)
    result = analyze_windows(req)
    csv_path = tmp_path / "table.csv"
    export_window_files(result, csv_path=csv_path)
    with csv_path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4
    for r in rows:
        st = result["unique_states"][r["state"]]
        region = (
            st["global"] if r["region_kind"] == "global" else st["windows"][r["region"]]
        )
        assert r["uniform_state_rcc_unit"] == "st_R"
        assert float(r["uniform_bits_per_st_R"]) == settings["g_bits"]
        assert r["uniform_scale_source"] == settings["scale_source"]
        assert float(r["uniform_state_rcc"]) == region["uniform_state_rcc"]
        assert float(r["transfer_defect_bits"]) == region["transfer_defect_bits"]
        assert float(r["supplied_D_bits"]) == region["supplied_reference"]["D_bits"]
        assert float(r["coordinate"]) == int(t[int(r["frame"])])
    pytest.importorskip("matplotlib")
    path, svg, bundle = (
        tmp_path / "req.json",
        tmp_path / "plot.svg",
        tmp_path / "data.rccbundle",
    )
    path.write_text(json.dumps(req))
    assert (
        main(
            [
                "window",
                "analyze",
                str(path),
                "--plot",
                str(svg),
                "--bundle",
                str(bundle),
            ]
        )
        == 0
    )
    assert "<svg" in svg.read_text()
    assert verify_analysis_bundle(bundle)["fresh_result"] == result


def test_missing_plot_dependency_preserves_bundle(tmp_path, settings, monkeypatch):
    from rcc_refcert.workflows import windows

    def no_plot(result, path, rows):
        result["execution"] = {
            "state": "partial",
            "reason": "optional_plot_dependency_missing",
        }

    monkeypatch.setattr(
        "rcc_refcert.workflows.reference_exports.window_figure", no_plot
    )
    v, t, s = arrays()
    req = reference_series_request(v, t, reference_density=s, **settings)
    path, archive = tmp_path / "req.json", tmp_path / "bundle.rccbundle"
    path.write_text(json.dumps(req))
    assert (
        main(
            [
                "window",
                "analyze",
                str(path),
                "--plot",
                str(tmp_path / "x.svg"),
                "--bundle",
                str(archive),
            ]
        )
        == 1
    )
    assert verify_analysis_bundle(archive)["fresh_result"] == windows.analyze_windows(
        req
    )


def test_ill_conditioned_equal_and_distinct_densities(settings):
    from rcc_refcert.workflows import density_series_request

    spectrum = np.array([0.5, 0.3, 0.2 - 2**-35, 2**-35])
    reference = np.diag(spectrum)
    different = np.diag(spectrum[[1, 0, 2, 3]])
    request = density_series_request(
        [reference, different], [0, 1], reference_density=reference, **settings
    )
    result = analyze_windows(request)
    equal, other = [
        result["unique_states"][f["state"]]["global"]["supplied_reference"]
        for f in result["frames"]
    ]
    assert (equal["D_bits"], equal["Dmax_unsmoothed_bits"]) == (0.0, 0.0)
    assert other["status"] == "numerical_unresolved"
    assert other["D_bits"] is other["Dmax_unsmoothed_bits"] is None


def test_diagonal_series_uses_vector_storage_through_save(settings, tmp_path):
    from rcc_refcert.workflows import diagonal_series_request

    settings.update(dims=[2] * 10, labels=list("abcdefghij"), partition=None)
    values = [1] * 1024
    limits = {"max_matrix_elements": 1026}
    req = diagonal_series_request(
        [values], [0], reference_weights=values, **settings, limits=limits
    )
    result = analyze_windows(req, limits=limits)
    archive = tmp_path / "diagonal.rccbundle"
    save_workflow_bundle(archive, req, result, limits=limits)
    assert verify_analysis_bundle(archive)["fresh_result"] == result
    with pytest.raises(ValueError, match="cached_reference_elements"):
        analyze_windows(req, limits={"max_matrix_elements": 1024})


def test_partial_reference_precision_remains_visible(settings, tmp_path):
    import csv

    from rcc_refcert.workflows import export_window_files, render_workflow_result

    v, t, _ = arrays()
    sigma = np.diag([0.5, 0.3, 0.2 - 5e-11, 5e-11])
    request = reference_series_request(v, t, reference_density=sigma, **settings)
    result = analyze_windows(request)
    st = result["unique_states"][result["frames"][0]["state"]]["global"]
    comparison = st["supplied_reference"]
    assert comparison["status"] == "partial_numeric"
    assert comparison["D_bits"] == pytest.approx(1)
    assert comparison["Dmax_unsmoothed_bits"] is None
    assert st["transfer_defect_bits"] is not None
    assert "unsmoothed Dmax = unresolved" in render_workflow_result(result)
    export_window_files(result, csv_path=tmp_path / "values.csv")
    with (tmp_path / "values.csv").open() as f:
        row = next(csv.DictReader(f))
    assert (
        row["D_status"] == "finite_numeric"
        and row["Dmax_status"] == "numerical_unresolved"
    )


def test_same_exact_singular_density_and_neighbor(settings, tmp_path):
    from rcc_refcert.workflows import density_series_request

    v = np.array([1, 1j, 1, -1j]) / 2
    reference = np.outer(v, v.conj())
    neighbor = reference.copy()
    neighbor[0, 0] += 2**-40
    neighbor[-1, -1] -= 2**-40
    req = density_series_request(
        [reference, neighbor], [0, 1], reference_density=reference, **settings
    )
    r = analyze_windows(req)
    a, b = [r["unique_states"][f["state"]]["global"] for f in r["frames"]]
    assert (
        a["supplied_reference"]["D_bits"],
        a["supplied_reference"]["Dmax_unsmoothed_bits"],
        a["transfer_defect_bits"],
    ) == (0, 0, 0)
    assert b["supplied_reference"]["status"] == "numerical_unresolved"
    path = tmp_path / "same.rccbundle"
    save_workflow_bundle(path, req, r)
    assert verify_analysis_bundle(path)["fresh_result"] == r
    invalid = density_series_request(
        [neighbor], [0], reference_density=neighbor, **settings
    )
    result = next(iter(analyze_windows(invalid)["unique_states"].values()))["global"]
    assert result["supplied_reference"]["D_bits"] is None


def test_identity_is_local_and_exact(settings):
    from rcc_refcert.workflows import density_series_request

    a, b = np.diag([1.0, 0.0, 0.0, 0.0]), np.diag([0.0, 1.0, 0.0, 0.0])
    # Same first-qubit state despite orthogonal global supports.
    # A tiny different marginal must not be promoted to this identity.
    c = a.copy()
    c[2, 2] = 2.0**-70
    r = analyze_windows(
        density_series_request([a, c], [0, 1], reference_density=b, **settings)
    )
    first, neighbor = [r["unique_states"][f["state"]] for f in r["frames"]]
    same = first["windows"]["one"]
    assert (
        same["supplied_reference"]["D_bits"],
        same["supplied_reference"]["Dmax_unsmoothed_bits"],
        same["transfer_defect_bits"],
    ) == (0.0, 0.0, 0.0)
    assert first["global"]["supplied_reference"]["D_bits"] is None
    assert neighbor["windows"]["one"]["supplied_reference"]["D_bits"] is None


def test_empty_marginal_of_distinct_states(settings):
    from rcc_refcert.workflows import density_series_request

    settings["windows"] = [{"id": "empty", "keep": []}]
    a, b = np.diag([1.0, 0.0, 0.0, 0.0]), np.diag([0.0, 1.0, 0.0, 0.0])
    request = density_series_request([a], [0], reference_density=b, **settings)
    state = next(iter(analyze_windows(request)["unique_states"].values()))
    empty = state["windows"]["empty"]
    assert empty["supplied_reference"]["D_bits"] == 0
    assert empty["supplied_reference"]["Dmax_unsmoothed_bits"] == 0
    assert empty["transfer_defect_bits"] == 0
    assert state["global"]["supplied_reference"]["D_bits"] is None


def test_dense_seven_qubit_mixed_identity():
    from rcc_refcert.workflows import density_series_request

    v = np.ones(128)
    w = np.tile([1j, 1], 64)
    rho = (np.outer(v, v) + np.outer(w, w.conj())) / 256
    settings = {
        "dims": [2] * 7,
        "labels": list("abcdefg"),
        "windows": [],
        "partition": None,
        "g_bits": 1,
        "source": "two exact dyadic projectors",
        "reference_source": "same mixed state",
        "scale_source": "one bit",
    }
    r = analyze_windows(
        density_series_request([rho], [0], reference_density=rho, **settings)
    )
    g = next(iter(r["unique_states"].values()))["global"]
    assert (
        g["supplied_reference"]["D_bits"],
        g["supplied_reference"]["Dmax_unsmoothed_bits"],
        g["transfer_defect_bits"],
    ) == (0.0, 0.0, 0.0)


def test_report_coordinates_identify_close_and_repeated_frames(settings):
    from rcc_refcert.workflows.reference_series import render_reference

    v, _, ref = arrays()
    times = [1.0, 1.0000001, 1.0]
    req = reference_series_request(
        [v[0], v[1], v[0]], times, reference_density=ref, **settings
    )
    result = analyze_windows(req)
    for details in (False, True):
        text = render_reference(result, details=details)
        headings = [line for line in text.splitlines() if line.startswith("time=")]
        assert headings == ["time=1 (frame 0)", "time=1.0000001", "time=1 (frame 2)"]
