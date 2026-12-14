"""Compare a six-spin Ising quench and its site-flipped states against uniform and thermal references."""

import argparse
import json
from pathlib import Path

import numpy as np
import qutip as qt

from rcc_refcert.workflows import (
    analyze_windows,
    export_window_files,
    reference_series_request,
    render_workflow_result,
    save_workflow_bundle,
)


def example(output, initial_field=2.0, final_field=0.5, beta=1.0):
    if not all(np.isfinite(x) for x in (initial_field, final_field, beta)):
        raise ValueError("fields and inverse temperature must be finite")
    n = 6
    eye = qt.qeye(2)

    def onsite(op, site):
        return qt.tensor([op if i == site else eye for i in range(n)])

    x = [onsite(qt.sigmax(), i) for i in range(n)]
    z = [onsite(qt.sigmaz(), i) for i in range(n)]
    bonds = -sum(z[i] * z[i + 1] for i in range(n - 1))
    hi, hf = bonds - initial_field * sum(x), bonds - final_field * sum(x)
    _, psi0 = hi.groundstate()
    t = np.linspace(0, 4, 9)
    # Shift the spectrum for the thermal exponential. The scalar cancels in Z.
    energies, eigenkets = hf.eigenstates()
    thermal = np.exp(
        -beta * (energies - (min(energies) if beta >= 0 else max(energies)))
    )
    sigma = sum(w * k.proj() for w, k in zip(thermal / thermal.sum(), eigenkets))
    amplitudes = np.asarray([k.overlap(psi0) for k in eigenkets])
    trajectory = [
        sum(
            c * k for c, k in zip(amplitudes * np.exp(-1j * energies * time), eigenkets)
        )
        for time in t
    ]
    labels = [f"s{i}" for i in range(n)]
    common = {
        "dims": [2] * n,
        "labels": labels,
        "windows": [
            {"id": "left_012", "keep": labels[:3]},
            {"id": "alternating_024", "keep": labels[::2]},
            {"id": "right_345", "keep": labels[3:]},
        ],
        "partition": {"left": labels[:3], "right": labels[3:]},
        "reference_density": sigma.full(),
        "g_bits": 2,
        "reference_source": f"Gibbs state at beta J={beta:g}, h_final/J={final_field:g}",
        "scale_source": "uniform reference, declared comparison scale of 2 bit/st_R",
    }
    origin = f"QuTiP {qt.__version__}, open six-spin Ising chain, J=hbar=1, h_initial={initial_field:g}, h_final={final_field:g}"
    output.mkdir(parents=True, exist_ok=False)
    for name, states, coordinate, source in [
        ("quench", trajectory, "time_J_over_hbar", origin),
        (
            "flipped",
            [x[0] * ket for ket in trajectory],
            "parent_time_J_over_hbar",
            f"Site-zero X applied separately to each saved frame of {origin}",
        ),
    ]:
        request = reference_series_request(
            [ket.full()[:, 0] for ket in states],
            t,
            source=source,
            coordinate_name=coordinate,
            **common,
        )
        result = analyze_windows(request)
        (output / f"{name}.json").write_text(json.dumps(request), encoding="utf-8")
        save_workflow_bundle(output / f"{name}.rccbundle", request, result)
        export_window_files(
            result, csv_path=output / f"{name}.csv", plot_path=output / f"{name}.svg"
        )
        print(f"{name.capitalize()} | {source}")
        print(render_workflow_result(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument(
        "--initial-field",
        type=float,
        default=2.0,
        help="initial transverse field in units of J (default: 2)",
    )
    parser.add_argument(
        "--final-field",
        type=float,
        default=0.5,
        help="post-quench transverse field in units of J (default: 0.5)",
    )
    parser.add_argument(
        "--beta", type=float, default=1.0, help="inverse temperature in 1/J"
    )
    options = parser.parse_args()
    example(options.output, options.initial_field, options.final_field, options.beta)
