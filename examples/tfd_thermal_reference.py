"""Compare one thermal-field double marginal with its own and a colder Gibbs state."""

import argparse
from pathlib import Path

import numpy as np

from rcc_refcert.workflows import (
    analyze_windows,
    diagonal_series_request,
    export_window_files,
)


def run(output=None):
    # H has energies (0,1,1,2). At beta=ln(2) the Gibbs weights are (4,2,2,1).
    target = np.array([4, 2, 2, 1])
    tfd = np.diag(np.sqrt(target / target.sum())).reshape(-1)
    marginal = tfd.reshape(4, 4) @ tfd.reshape(4, 4).T
    np.testing.assert_allclose(marginal, np.diag(target / target.sum()), atol=1e-15)
    if output:
        output.mkdir(parents=True, exist_ok=True)
    source = "Two-qubit marginal of a four-qubit thermal-field double at beta=ln(2)"
    print(source)
    for label, beta, weights in [
        ("same-temperature", "ln(2)", target.tolist()),
        ("colder", "2 ln(2)", [16, 4, 4, 1]),
    ]:
        req = diagonal_series_request(
            [target.tolist()],
            [0],
            reference_weights=weights,
            dims=[2, 2],
            labels=["a", "b"],
            windows=[{"id": "a", "keep": ["a"]}],
            partition=None,
            g_bits=1,
            source=source,
            reference_source=f"Gibbs weights {weights} on the marginal",
            scale_source="Uniform scale, 1 bit per slot",
        )
        result = analyze_windows(req)
        state = result["unique_states"][result["frames"][0]["state"]]
        regions = [("Global", state["global"]), ("Window a", state["windows"]["a"])]
        if label == "same-temperature":
            print(f"Uniform reference, g_R = {result['g_bits']:g} bit/st_R")
            for name, row in regions:
                print(
                    f"  {name}: C_R = {row['uniform_state_rcc']:.6f} st_R, "
                    f"unsmoothed Dmax = {row['uniform_Dmax_unsmoothed_bits']:.9g} bits"
                )
        print(f"{label.capitalize()} Gibbs reference, beta={beta}")
        for name, row in regions:
            ref = row["supplied_reference"]
            print(
                f"  {name}: Q = {row['reference_charge_bits']:.9g} bits, "
                f"D = {ref['D_bits']:.9g} bits, "
                f"delta = {row['transfer_defect_bits']:.9g} bits, "
                f"unsmoothed Dmax = {ref['Dmax_unsmoothed_bits']:.9g} bits"
            )
        if output:
            export_window_files(
                result,
                csv_path=output / f"{label}.csv",
                plot_path=output / f"{label}.svg",
            )
            if (
                result.get("execution", {}).get("reason")
                == "optional_plot_dependency_missing"
            ):
                print(
                    f"Wrote {label}.csv. Install rcc-refcert[plots] to generate the SVG."
                )
    print(
        "Cooling the reference increases D and Dmax while the target and its uniform-reference RCC stay fixed."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    run(parser.parse_args().output)
