"""Tabulate and plot the scientific values already computed for each frame."""

import csv
import io
from collections import defaultdict

from .cli import write_atomic
from .windows import save_window_figure, window_figure


def export_reference_series(result, csv_path, plot_path, overwrite):
    columns = (
        "frame",
        "coordinate",
        "coordinate_name",
        "region_kind",
        "region",
        "state",
        "uniform_state_rcc",
        "uniform_D_bits",
        "supplied_D_bits",
        "supplied_Dmax_bits",
        "reference_status",
        "D_status",
        "Dmax_status",
        "reference_charge_bits",
        "transfer_defect_bits",
        "partition_mutual_information_bits",
        "uniform_state_rcc_unit",
        "uniform_bits_per_st_R",
        "uniform_scale_source",
        "transfer_defect_status",
    )
    stream = io.StringIO(newline="") if csv_path is not None else None
    if stream is not None:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
    series = defaultdict(list)
    for i, frame in enumerate(result["frames"]):
        state = result["unique_states"][frame["state"]]
        regions = [("global", "global", state["global"])]
        regions.extend(
            ("window", name, value) for name, value in state["windows"].items()
        )
        for kind, name, value in regions:
            supplied = value["supplied_reference"]
            row = {
                "frame": i,
                "coordinate": frame["coordinate"],
                "coordinate_name": result["coordinate_name"],
                "region_kind": kind,
                "region": name,
                "state": frame["state"],
                "uniform_state_rcc": value["uniform_state_rcc"],
                "uniform_D_bits": value["uniform_D_bits"],
                "supplied_D_bits": supplied["D_bits"],
                "supplied_Dmax_bits": supplied["Dmax_unsmoothed_bits"],
                "reference_status": supplied["status"],
                "D_status": supplied.get("D_status", supplied["status"]),
                "Dmax_status": supplied.get("Dmax_status", supplied["status"]),
                "reference_charge_bits": value.get("reference_charge_bits"),
                "transfer_defect_bits": value.get("transfer_defect_bits"),
                "transfer_defect_status": value.get("transfer_defect_status")
                or (
                    "negative_infinity"
                    if supplied["status"] == "positive_infinity"
                    else "finite_numeric"
                    if value.get("transfer_defect_bits") is not None
                    else "numerical_unresolved"
                    if "transfer_defect_bits" in value
                    else ""
                ),
                "partition_mutual_information_bits": state["mutual_information_bits"]
                if kind == "global"
                else None,
            }
            if stream is not None:
                serialized = {
                    **row,
                    "uniform_state_rcc_unit": result["unit"],
                    "uniform_bits_per_st_R": result["g_bits"],
                    "uniform_scale_source": result["scale_source"],
                }
                if supplied["status"] == "positive_infinity":
                    serialized.update(
                        supplied_D_bits="+inf",
                        supplied_Dmax_bits="+inf",
                        transfer_defect_bits="-inf",
                    )
                writer.writerow(serialized)
            if plot_path is not None:
                series[(kind, name)].append(row)
    if stream is not None:
        write_atomic(csv_path, stream.getvalue(), overwrite=overwrite)
    if plot_path is None:
        return
    figure = window_figure(result, plot_path, len(series))
    if figure is None:
        return
    fig, _ = figure
    fig.clear()
    g = result["g_bits"]
    unit = "bit" if g == 1 else "bits"
    quantities = [
        (
            "uniform_state_rcc",
            rf"RCC under the uniform reference ($\mathrm{{st}}_R$, $g_R={g:g}$ {unit}/$\mathrm{{st}}_R$)",
        ),
        ("supplied_D_bits", "D to the supplied reference (bits)"),
        ("supplied_Dmax_bits", "Unsmoothed Dmax to the supplied reference (bits)"),
    ]
    if result["schema_version"] >= 2:
        quantities.extend(
            [
                ("reference_charge_bits", "Reference charge Q (bits)"),
                ("transfer_defect_bits", "Transfer defect δ (bits)"),
            ]
        )
    if result["partition"] is not None:
        quantities.append(
            ("partition_mutual_information_bits", "Partition mutual information (bits)")
        )
    panels = []
    for field, label in quantities:
        data = []
        for index, ((kind, name), rows) in enumerate(series.items()):
            if field == "partition_mutual_information_bits" and kind != "global":
                continue
            exceptional = defaultdict(list)
            for r in rows:
                if r[field] is None:
                    status_key = {
                        "supplied_Dmax_bits": "Dmax_status",
                        "transfer_defect_bits": "transfer_defect_status",
                    }.get(field, "D_status")
                    status = r[status_key]
                    exceptional[status].append(r["coordinate"])
            data.append(
                (
                    index,
                    name if kind == "global" else f"window {name}",
                    rows,
                    exceptional,
                )
            )
        panels.append((field, label, data))
    missing_counts = [sum(len(entry[3]) for entry in data) for _, _, data in panels]
    heights = [2.1 + 0.24 * n for n in missing_counts]
    fig.set_size_inches(9.2, sum(heights) + 0.8)
    # Nested diagnostic strips share the same physical time axis as every panel.
    fig.set_layout_engine(None)
    fig.subplots_adjust(
        left=0.22 if any(missing_counts) else 0.09,
        right=0.98,
        top=1.0 - 0.65 / fig.get_figheight(),
        bottom=0.045,
        hspace=0.37,
    )
    grid = fig.add_gridspec(len(panels), 1, height_ratios=heights)
    first_axis = None
    for cell, (field, label, data), missing_count in zip(grid, panels, missing_counts):
        if missing_count:
            chart, strip = cell.subgridspec(
                2, 1, height_ratios=[2.1, 0.26 * missing_count], hspace=0.07
            )
        else:
            chart, strip = cell, None
        axis = fig.add_subplot(chart, sharex=first_axis)
        missing_axis = (
            fig.add_subplot(strip, sharex=axis) if strip is not None else None
        )
        axis.set_title(label, loc="left")
        axis.grid(axis="y", color="0.9", linewidth=0.6)
        labels = []
        finite = False
        for index, name, rows, exceptional in data:
            finite |= any(r[field] is not None for r in rows)
            (line,) = axis.plot(
                [r["coordinate"] for r in rows],
                [float("nan") if r[field] is None else r[field] for r in rows],
                linestyle=("-", "--", "-.", ":")[index % 4],
                marker="o",
                markersize=3,
                label=name,
            )
            for status, coordinates in exceptional.items():
                if status in ("positive_infinity", "negative_infinity") and field in (
                    "supplied_D_bits",
                    "supplied_Dmax_bits",
                    "transfer_defect_bits",
                ):
                    name_status, marker = (
                        ("−∞", "v") if field == "transfer_defect_bits" else ("+∞", "^")
                    )
                else:
                    name_status, marker = "unresolved", "x"
                missing_axis.scatter(
                    coordinates,
                    [len(labels)] * len(coordinates),
                    marker=marker,
                    color=line.get_color(),
                    s=24,
                )
                labels.append(f"{name} · {name_status}")
        if not finite:
            axis.set_yticks([])
            axis.text(
                0.5,
                0.5,
                "No finite values",
                transform=axis.transAxes,
                ha="center",
                color="0.4",
            )
        if missing_axis is not None:
            missing_axis.set_ylim(len(labels) - 0.5, -0.5)
            missing_axis.set_yticks(
                range(len(labels)), labels, fontsize="small", parse_math=False
            )
            missing_axis.spines[["left", "right", "top"]].set_visible(False)
            axis.tick_params(labelbottom=False)
        if first_axis is None:
            first_axis = axis
            legend = axis.legend(
                frameon=False, fontsize="small", ncols=min(3, len(data))
            )
            for text in legend.get_texts():
                text.set_parse_math(False)
        bottom = missing_axis if missing_axis is not None else axis
        if field == quantities[-1][0]:
            bottom.set_xlabel(result["coordinate_name"], parse_math=False)
        else:
            bottom.tick_params(labelbottom=False)
    save_window_figure(fig, plot_path, overwrite)
