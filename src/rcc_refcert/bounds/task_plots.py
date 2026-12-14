"""Plot the quantities already reported by each task-count design."""

from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from textwrap import fill

from ..workflows.windows import save_window_figure
from .contracts import canonical_hash
from .measurement_evidence import count_origin_label, report_sources
from .scalar import InputError, probability_text, response_percent_label
from .stratified_observations import contrast_label


def coverage(value):
    return (
        "coverage unassigned"
        if value is None
        else "coverage ≥ " + probability_text(value)
    )


def _series(result):
    version = result["schema_version"]
    if version == 1:
        ci = coverage(result["joint_coverage_at_least"])
        means = result["task_mean"]
        bars = [
            ("Target mean", means["target"]),
            ("Reference mean", means["reference"]),
        ]
        for name, field in (
            ("Target lower", "target_lower"),
            ("Reference upper", "reference_upper"),
        ):
            bars.append((name, result[field]))
        margins = [
            ("Point margin", result["point_margin"]),
            ("Statistical margin", result["statistical_margin"]),
        ]
        transfer = result.get("physical_transfer")
        if transfer:
            margins.append(("After bias bound", transfer["net_margin"]))
        model = (
            ""
            if not transfer
            else "\n"
            + transfer["decision"].replace("_", " ")
            + " · "
            + coverage(transfer["joint_coverage_at_least"])
        )
        return [
            ("Equal weight per task · " + ci, "Event response (%)", bars),
            (
                f"Budget in paid pure resets: ≤ {result['max_resets']}" + model,
                "Margin (percentage points)",
                margins,
            ),
        ]
    if version == 2:
        ci = result.get("confidence_interval") or {}
        return [
            (
                f"Paired difference · {coverage(result['coverage_at_least'])}",
                "Difference (percentage points)",
                [
                    ("Point difference", result["point_difference"]),
                    ("Lower endpoint", ci.get("lower")),
                    ("Upper endpoint", ci.get("upper")),
                ],
            )
        ]
    if version == 3:
        if not result["contrasts"]:
            return [
                (
                    "Fixed design weights · no contrasts specified",
                    "Event response (%)",
                    [
                        (fill(key, 42), mix["point"])
                        for key, mix in result["mixtures"].items()
                    ],
                )
            ]
        return [
            (
                "Fixed design weights · " + coverage(result["joint_coverage_at_least"]),
                "Statistical margin (percentage points)",
                [
                    (fill(contrast_label(key, value), 42), value["statistical_margin"])
                    for key, value in result["contrasts"].items()
                ],
            )
        ]
    transfer = result.get("physical_transfer") or {}
    conflict = transfer.get("decision") == "incompatible_model_evidence"
    return [
        (
            "Budget margins by response layer",
            "Margin (percentage points)",
            [
                (
                    "Observed q · "
                    + coverage(result.get("observed_joint_coverage_at_least")),
                    result.get("observed_margin_lower"),
                ),
                (
                    "Calibrated p · "
                    + coverage(result.get("calibrated_joint_coverage_at_least")),
                    result.get("corrected_margin_lower"),
                ),
                (
                    "Model · "
                    + transfer.get("decision", "awaiting evidence").replace("_", " ")
                    + "\n"
                    + coverage(transfer.get("joint_coverage_at_least"))
                    + (" · diagnostic only" if conflict else ""),
                    transfer.get("net_margin"),
                ),
            ],
        )
    ]


def _event_expression(event):
    if "bit" in event:
        return f"{event['bit']} = {event['equals']}"
    if "parity" in event:
        return f"{event['parity']} parity on {', '.join(event['axes'])}"
    if "accepted" in event:
        return f"{', '.join(event['accepted'])} on {', '.join(event['axes'])}"
    terms = event["of"] if "at_least" in event else event["all_of"]
    minimum = event.get("at_least", len(terms))
    parts = [_event_expression(term) for term in terms]
    if minimum == len(terms):
        return "(" + " AND ".join(parts) + ")"
    if minimum == 1:
        return "(" + " OR ".join(parts) + ")"
    return f"at least {minimum} of {len(parts)} (" + "; ".join(parts) + ")"


def _event_label(event):
    expression = _event_expression(event)
    if len(expression) <= 180:
        return expression
    # Match the digest of event.json in the bundle. Never show a truncated
    # conjunction as if it were the complete event.
    if "at_least" in event:
        summary = f"at least {event['at_least']} of {len(event['of'])} conditions"
    elif "all_of" in event:
        summary = f"all {len(event['all_of'])} conditions"
    elif "accepted" in event:
        summary = f"{len(event['accepted'])} accepted outcomes"
    else:
        summary = "bit test" if "bit" in event else f"{event['parity']} parity"
    return (
        f"{summary} (observations.event, SHA-256 prefix {canonical_hash(event)[:16]})"
    )


def export_task_plot(result, path, *, request, overwrite=False):
    if result.get("schema") != "rcc-refcert.task-observation-result":
        raise InputError(
            "--plot requires a task-count result (paired, stratified, reset or calibrated)"
        )
    if Path(path).suffix.lower() != ".svg":
        raise InputError("--plot requires an .svg destination for task counts")
    try:
        from matplotlib import rc_context
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
    except ImportError as exc:
        raise InputError(
            "Install rcc-refcert[plots] to export a task-count figure"
        ) from exc
    panels = _series(result)
    fig = Figure(
        figsize=(
            9.8 if result["schema_version"] == 4 else 7.6,
            sum(max(2.8, 0.42 * len(rows) + 1.5) for _, _, rows in panels),
        ),
        layout="constrained",
    )
    sampling = request["sampling"]
    acq = request.get("acquisition", {})
    budget = request.get("budget", {})
    origin = acq.get("origin", sampling.get("origin"))
    source = (
        acq.get("device")
        or sampling.get("design_source")
        or sampling.get("selection_source")
    )
    target = budget.get("target_id") or sampling.get("family_id") or "Task comparison"
    title = [target]
    if result["schema_version"] == 2:
        title.append(
            f"Event-rate difference: {result['target_label']} minus {result['reference_label']}"
        )
    if origin == "synthetic_fixture" and source == "frozen fixture":
        source = "fixed sample sizes for the example"
    if source and not origin:
        source = f"Design source: {source}"
    if origin or source:
        label = count_origin_label(origin) if origin else None
        title.append(" · ".join(part for part in (label, source) if part))
    if sampling.get("analysis_role") == "counterfactual_mapping":
        title.append("Alternative decoding of the same counts")
    if sampling.get(
        "analysis_timing", sampling.get("method_timing")
    ) == "retrospective" or result.get("conclusion") in {
        "retrospective_fixed_procedure",
        "acquisition_qualification_unverified",
        "descriptive_only",
    }:
        title.append("Descriptive replay · acquisition coverage unassigned")
    sources = report_sources(request)
    if "transfer" in sources:
        title.append("Bias bound as declared: " + sources["transfer"]["bias_source"])
    title.append("Event: " + _event_label(request["observations"]["event"]))
    if "max_resets" in budget:
        title.append(
            f"{budget['width']}-qubit uniform register · paid pure resets per path ≤ {budget['max_resets']} · trace tolerance {budget['epsilon']}"
        )
    else:
        title.append(result.get("estimand", sampling["method"]).replace("_", " "))
    canvas = FigureCanvasAgg(fig)
    renderer = canvas.get_renderer()
    from matplotlib.font_manager import FontProperties

    font = FontProperties(size=10)
    width = fig.get_figwidth() * fig.dpi * 0.95
    wrapped = []
    for line in title:
        current = ""
        for word in line.split():
            candidate = (current + " " + word).strip()
            if (
                current
                and renderer.get_text_width_height_descent(candidate, font, False)[0]
                > width
            ):
                wrapped.append(current)
                current = ""
            current = (current + " " + word).strip()
            while (
                renderer.get_text_width_height_descent(current, font, False)[0] > width
            ):
                low, high = 1, len(current)
                while low < high:
                    middle = (low + high + 1) // 2
                    if (
                        renderer.get_text_width_height_descent(
                            current[:middle], font, False
                        )[0]
                        <= width
                    ):
                        low = middle
                    else:
                        high = middle - 1
                wrapped.append(current[:low])
                current = current[low:]
        wrapped.append(current)
    title = "\n".join(wrapped)
    fig.set_figheight(fig.get_figheight() + 0.25 * len(title.splitlines()) + 0.5)
    fig.suptitle(title, fontsize=10, ha="left", x=0.02, parse_math=False)
    values = []
    for ax, (title, label, rows) in zip(
        fig.subplots(len(panels), 1, squeeze=False)[:, 0], panels
    ):
        ax.set_title(title, loc="left", parse_math=False)
        for i, (name, value) in enumerate(rows):
            if value is None:
                ax.text(
                    0.02,
                    i,
                    "unavailable",
                    transform=ax.get_yaxis_transform(),
                    va="center",
                    color="0.4",
                )
            else:
                percent = 100 * Fraction(value)
                x = float(percent)
                if x == 0 and percent:
                    tiny = Decimal(percent.numerator) / Decimal(percent.denominator)
                    number = format(tiny, "+.3E")
                elif label == "Event response (%)":
                    number = response_percent_label(value)
                else:
                    number = format(x, "+.4g") if x else "0"
                color = "#2d698b" if x >= 0 else "#a4543a"
                if (
                    name.startswith("Model · ")
                    and (result.get("physical_transfer") or {}).get("decision")
                    == "incompatible_model_evidence"
                ):
                    color = "#838c92"
                ax.barh(i, x, color=color)
                value_label = ax.annotate(
                    number,
                    (x, i),
                    xytext=(4 if x >= 0 else -4, 0),
                    textcoords="offset points",
                    va="center",
                    ha="left" if x >= 0 else "right",
                )
                value_label.set_in_layout(False)
                values.append(value_label)
        ax.set_yticks(range(len(rows)), [name for name, _ in rows])
        for tick in ax.get_yticklabels():
            tick.set_parse_math(False)
        ax.set_ylim(max(0.5, len(rows) - 0.5), -0.5)
        ax.axvline(0, color="0.35", linewidth=0.7)
        ax.margins(x=0.28)
        if label == "Event response (%)":
            left, right = ax.get_xlim()
            ax.set_xticks(
                [
                    tick
                    for tick in ax.get_xticks()
                    if max(0, left) <= tick <= min(100, right)
                ]
            )
        ax.set_xlabel(label)
    # A very short negative bar can put its sign over the row label.
    # Measure after layout, then use the clear side of zero if needed.
    canvas.draw()
    renderer = canvas.get_renderer()
    for value_label in values:
        box = value_label.get_window_extent(renderer)
        axis = value_label.axes.bbox
        x, row = value_label.xy
        pad = renderer.points_to_pixels(3)
        if (x < 0 and box.x0 < axis.x0 + pad) or (x >= 0 and box.x1 > axis.x1 - pad):
            value_label.xy = (0, row)
            value_label.set_position((4 if x < 0 else -4, 0))
            value_label.set_ha("left" if x < 0 else "right")
    with rc_context({"svg.fonttype": "none"}):
        save_window_figure(fig, path, overwrite)
