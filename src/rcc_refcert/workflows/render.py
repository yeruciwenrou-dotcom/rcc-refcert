"""Human and machine views of the same stored scientific result."""

from __future__ import annotations

import json
import textwrap

from .core import InputError

PLOT_FAILURE_MESSAGES = {
    "optional_plot_dependency_missing": 'install Matplotlib with python -m pip install "matplotlib>=3.8" and rerun the command.',
    "optional_plot_row_limit": "the figure supports up to 128 rows. Select fewer windows or export the full table with --csv.",
}


def validate_width(width):
    if type(width) is not int or not 40 <= width <= 240:
        raise InputError("width: choose an integer from 40 to 240")


def render_probe(entry, *, width=80):
    """Read a probe's scientific purpose before exporting its matrix inputs."""
    validate_width(width)
    parameters = ", ".join(
        f"{key}={value}" for key, value in entry["parameter_defaults"].items()
    )
    windows = "; ".join(
        f"{window['id']} ({', '.join(window['keep'])})" for window in entry["windows"]
    )
    command = (
        "cost" if entry["request_template"]["kind"] == "cost_analysis" else "window"
    )
    run_commands = [
        f"python -m rcc_refcert probe export {entry['probe_id']} > probe.json",
        f"python -m rcc_refcert {command} analyze probe.json",
    ]
    lines = [
        entry["title"],
        f"Probe: {entry['probe_id']} (revision {entry['revision']})",
        "",
        f"Question: {entry['research_question']}",
        f"Input: {entry['data_origin']}",
        f"Reference: {entry['reference']}",
        f"Default parameters: {parameters}",
        f"Windows: {windows}",
        (
            "Dividing the entropy deficit by log2(Gamma) gives the state-side "
            "complexity C in st_R. Across a partition A | B, the correlation "
            "contribution is I(A:B) / log2(Gamma) in the same units."
        ),
        "",
        "Expected results at the default parameters:",
    ]
    for key, value in entry["expected_checks"].items():
        if key in ("final_target_probability", "six_slot_target_probability"):
            slots = 8 if key == "final_target_probability" else 6
            lines.append(
                f"  Target qubit q1 ground-state probability after {slots} slots: {value}"
            )
            continue
        label = key.replace("_", " ").replace("ghz", "GHZ")
        lines.append(
            f"  {label[0].upper() + label[1:]}: {json.dumps(value, ensure_ascii=False)}"
        )
    lines.extend(
        [
            "",
            f"Comparison: {entry['distinguishes']}",
            f"Control and interpretation: {entry['known_counterexample']}",
            f"Parameter changes: {entry['parameter_guidance']}",
            "",
            "Run this probe:",
            *run_commands,
            "",
            "Use 'probe show ID --format json' for the complete probe record.",
        ]
    )
    return (
        "\n".join(
            textwrap.fill(
                line, width=width, subsequent_indent="  ", break_on_hyphens=False
            )
            if line and line not in run_commands
            else line
            for line in lines
        )
        + "\n"
    )


def _decision_label(value):
    return {
        "certified_optimal": "certified optimum",
        "certified_interval": "certified interval; gap remains",
        "lower_bound_only": "lower bound established",
        "numerical_analysis": "numerical candidate diagnostics",
        "evidence_conflict": "conflicting evidence; no valid interval",
        "window_analysis": "window profiles evaluated",
        "numerical_unresolved": "numerical evidence unresolved",
    }.get(value, str(value).replace("_", " "))


def _delivery_lines(result):
    lines = []
    for name, delivery in result.get("delivery", {}).items():
        label = "CSV" if name == "csv" else name.capitalize()
        if delivery["state"] == "failed":
            reason = delivery["reason"]
            if name == "plot":
                reason = PLOT_FAILURE_MESSAGES.get(reason, reason)
            lines.append(f"{label} was not saved to {delivery['path']}: {reason}")
        elif delivery["state"] == "saved":
            lines.append(f"{label} saved to {delivery['path']}.")
    return lines


def density_check_lines(diagnostic, details):
    reason = diagnostic.get("reason", "invalid density matrix")
    if reason.startswith("roundoff is unresolved"):
        reason = (
            "the strict check found a discrepancy within the numerical tolerance. "
            "To analyze a corrected copy, select roundoff_only and set a repair budget"
        )
    if reason == "roundoff correction exceeds repair_budget":
        required = diagnostic["perturbation_trace_norm_half"]
        budget = diagnostic["policy"]["repair_budget"]
        amount, limit = f"{required:.6g}", f"{budget:.6g}"
        if amount == limit:
            amount, limit = repr(required), repr(budget)
        reason = f"required correction {amount} exceeds the repair budget of {limit}"
    lines = [reason]
    if details and "trace_error" in diagnostic:
        policy = diagnostic["policy"]
        lines.append(
            f"Density tolerance {policy['tolerance']:.6g}: trace error {diagnostic['trace_error']:.6g}, "
            f"Hermiticity error {diagnostic['hermiticity_error']:.6g}, "
            f"minimum eigenvalue {diagnostic['minimum_eigenvalue']:.6g}."
        )
        lines.append(
            "Check the normalization, Hermiticity and positivity of the input matrix."
        )
        if (
            "perturbation_trace_norm_half" in diagnostic
            and diagnostic.get("reason") != "roundoff correction exceeds repair_budget"
        ):
            lines.append(
                f"Required correction {diagnostic['perturbation_trace_norm_half']:.6g}, "
                f"declared repair budget {policy['repair_budget']:.6g}."
            )
    return lines


def _repair_note(diagnostic):
    return (
        "Half the trace norm of the diagnostic correction: "
        f"{diagnostic['perturbation_trace_norm_half']:.6g} "
        f"against a repair budget of {diagnostic['policy']['repair_budget']:.6g}."
    )


def _comparison_task(row):
    model = row.get("model_id")
    target = row.get("target_source") or row.get("target_digest")
    label = (
        f"Model {model}, full target: {target}"
        if model and target
        else f"Task {row['task_core_digest'][:12]}"
    )
    return f"{label.rstrip('.')}. Trace-distance tolerance: {row['epsilon_exact']}."


def _slot_unit(count):
    return "slot" if count == 1 else "slots"


def render_workflow_result(result, *, format="text", details=False, width=80):
    """Render a workflow result as a text or Markdown research report."""
    if format == "json":
        return json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if format not in {"text", "markdown"}:
        raise InputError("format: choose text, json or markdown")
    validate_width(width)
    if result.get("kind") == "reference_analysis":
        from .reference_series import render_reference

        lines = render_reference(result, details=details).splitlines()
        return _format_report(
            lines + _delivery_lines(result), format, width, break_long_words=False
        )
    if result.get("kind") in ("finite_study", "pvm_windows"):
        if result["kind"] == "finite_study":
            from .studies import render_study as render_measurement
        else:
            from .pvm_render import render_pvm as render_measurement
        lines = render_measurement(result, details=details).splitlines()
        lines.extend(_delivery_lines(result))
        return _format_report(lines, format, width, break_long_words=False)
    if result.get("schema") == "rcc-refcert.cost-comparison":
        lines = [
            "RCC cost comparison",
            "All results use the same preparation task and tolerance."
            if result["comparable_task"]
            else "The preparation tasks or tolerances differ. Each result is shown separately.",
        ]
        lines.append("Cost unit: atomic slots, including halt.")
        lines.append("Each row uses only the evidence supplied for that run.")
        if result["comparable_task"]:
            lines.append(_comparison_task(result["rows"][0]))
        tasks = {}
        if not result["comparable_task"]:
            for row in result["rows"]:
                tasks.setdefault(_comparison_task(row), set()).add(
                    row["task_core_digest"]
                )
        for row in result["rows"]:
            if not result["comparable_task"]:
                label = _comparison_task(row)
                if len(tasks[label]) > 1 and not details:
                    label += f" Task {row['task_core_digest'][:12]}."
                lines.append(label)
            lower = row["lower_bound_slots"]
            upper = row["upper_bound_slots"]
            lower_text = "unavailable" if lower is None else str(lower)
            upper_text = "unavailable" if upper is None else str(upper)
            lines.append(
                f"Run {row['run_id'] if details else row['run_id'][:12]}: "
                f"lower={lower_text}, upper={upper_text}; {_decision_label(row['decision'])}."
            )
            if row.get("additive_overhead_upper", 0) and upper is not None:
                gap = row["additive_overhead_upper"]
                witnesses = ", ".join(row.get("upper_witness_ids", ()))
                program = witnesses or "this run's best feasible program"
                lines.append(
                    f"  A better preparation could save at most {gap} {_slot_unit(gap)} "
                    f"over {program}."
                )
            elif row["decision"] == "certified_optimal" and row.get(
                "upper_witness_ids"
            ):
                witnesses = ", ".join(row["upper_witness_ids"])
                lines.append(f"  Optimal {upper}-slot preparation: {witnesses}.")
            if details:
                lines.append(f"  Task identity: {row['task_core_digest']}")
            if "criterion_status" in row:
                name, threshold = next(iter(result["criterion"].items()))
                label = (
                    "additive gap (slots)"
                    if name == "additive_gap"
                    else "multiplicative factor"
                )
                lines.append(f"  {label} <= {threshold}: {row['criterion_status']}")
        for saving in result.get("candidate_savings", ()):
            saved = saving["slots_saved_by_best_candidate"]
            if saved:
                run_id = saving["run_id"] if details else saving["run_id"][:12]
                lines.append(
                    f"Switching from the best feasible program in run {run_id} to the "
                    f"lowest-cost program shown saves {saved} {_slot_unit(saved)}."
                )
    elif result["kind"] == "cost_analysis":
        cost = result["cost"]
        model_id = result["effective_request"]["model"]["id"]
        lines = [f"RCC preparation cost in model {model_id}"]
        provenance = result["effective_request"]["target"].get("provenance", {})
        if provenance.get("source"):
            lines.append(f"Full target: {provenance['source']}")
        lines.append(f"Target trace-distance tolerance: {cost['epsilon_exact']}")
        if cost["interval_slots"] is not None:
            lower, upper = cost["interval_slots"]
            lines.append(
                f"Certified interval for the optimal preparation cost: [{lower}, {upper}] "
                "atomic slots, including halt."
            )
        elif cost["decision"] != "numerical_analysis":
            if cost["decision"] == "evidence_conflict":
                lines.append(
                    "The lower bound exceeds the supplied upper bound. The evidence does not establish a cost interval."
                )
            lower = cost["lower_bound_slots"]
            upper = cost["upper_bound_slots"]
            lines.append(
                "Strict lower bound: unavailable"
                if lower is None
                else f"Lower bound: {lower} atomic {_slot_unit(lower)}"
            )
            lines.append(
                "Feasible upper bound: unavailable"
                if upper is None
                else f"Feasible upper bound: {upper} atomic {_slot_unit(upper)}"
            )
        target_check = (result.get("diagnostics") or {}).get("target")
        if target_check and target_check["outcome"] != "pass":
            reason, *checks = density_check_lines(target_check, details)
            lines.append(f"Target density matrix: {reason}.")
            lines.extend("  " + check for check in checks)
        elif target_check and target_check.get("repair_applied"):
            lines.append("Candidate distances use the original target matrix.")
            if details:
                lines.append("  Target: " + _repair_note(target_check))
        if any(
            (row.get("output_diagnostics") or {}).get("repair_applied")
            for row in result.get("candidates", [])
        ):
            lines.append(
                "Output corrections affect diagnostics only. Distances use the original outputs."
            )
        gap = cost["additive_overhead_upper"]
        if gap == 0 and cost.get("upper_witness_ids"):
            lines.append(
                "Programs attaining the optimum: "
                + ", ".join(cost["upper_witness_ids"])
                + "."
            )
        elif gap:
            lines.append(
                f"The best supplied program costs at most {gap} {_slot_unit(gap)} more than the optimum."
            )
        selection = result.get("gain_selection")
        if selection:
            if "submitted" in selection:
                rejection = selection["submitted"]
                lines.append(
                    f"Submitted gain certificate ({rejection['outcome']}): {rejection['message']}"
                )
            source = {
                "user": "supplied in the request",
                "saved_certificate": "verified certificate from the saved bundle",
                "preset": "model preset",
                "reference": "constructed from the reference",
            }[selection["source"]]
            lines.append(f"Verified gain certificate: {source}.")
        lines.append("Candidate programs:")
        if not result["candidates"]:
            lines.append("  No candidate supplied.")
        for c in result["candidates"]:
            if c["legality"] != "pass":
                lines.append(f"  {c['id']}: invalid program; {c['error']}")
            else:
                slots = c["slots"]
                name = f"  {c['id']}: {slots} {_slot_unit(slots)}"
                if c["evidence"] == "exact_rational":
                    status = "met" if c["target_satisfied"] else "not met"
                    lines.append(
                        f"{name}, trace distance {c['trace_distance_exact']}, tolerance {status}."
                    )
                    continue
                output_check = c.get("output_diagnostics")
                status = c["numerical_target_status"]
                if details and output_check and output_check.get("repair_applied"):
                    lines.append(f"  {c['id']} output: " + _repair_note(output_check))
                if output_check and output_check["outcome"] != "pass":
                    reason, *checks = density_check_lines(output_check, details)
                    lines.append(f"  {c['id']} output density matrix: {reason}.")
                    lines.extend("    " + check for check in checks)
                elif (
                    status == "unresolved"
                    and output_check
                    and target_check
                    and target_check["outcome"] == "pass"
                    and c.get("comparison_tolerance") is not None
                ):
                    lines.append(
                        f"  {c['id']}: the distance is within the numerical comparison "
                        f"threshold ({c['comparison_tolerance']:.6g}) of the requested tolerance."
                    )
                estimate = c["trace_distance_numeric"]
                distance = "unavailable" if estimate is None else f"{estimate:.10g}"
                label = (
                    "tolerance unresolved"
                    if status == "unresolved"
                    else status.replace("_", " ")
                )
                lines.append(f"{name}, estimated trace distance {distance}, {label}.")
        if result["epsilon_scan"]:
            lines.append("Tolerance scan:")
            for point in result["epsilon_scan"]:
                c = point["cost"]
                lower = c["lower_bound_slots"]
                upper = c["upper_bound_slots"]
                lower_text = (
                    "no lower bound established" if lower is None else f"lower={lower}"
                )
                upper_text = (
                    "no feasible upper bound established"
                    if upper is None
                    else f"upper={upper}"
                )
                lines.append(
                    f"  epsilon={point['epsilon_exact']}: {lower_text}, {upper_text}; {_decision_label(c['decision'])}"
                )
        if details and result["gain_bound"] is not None:
            lines.extend(
                [
                    "Lower-bound method: exact reference-envelope gain budget",
                    f"Task identity: {result['digests']['task_core']}",
                    f"Gain threshold: {result['gain_bound']['threshold_exact']}",
                    f"Budget stop: {result['gain_bound']['stop_reason'].replace('_', ' ')}",
                ]
            )
        if cost["decision"] == "numerical_analysis":
            lines.append(
                "Trace distances are numerical estimates. The strict preparation-cost interval is unresolved."
            )
        if result.get("windows"):
            lines.append(
                "Candidate trajectory windows: "
                + _decision_label(
                    result["windows"].get("decision", result["windows"].get("status"))
                )
            )
            if details and "profiles" in result["windows"]:
                from .windows import window_report_lines

                lines.extend(window_report_lines(result["windows"], details=False))
            elif "profiles" in result["windows"]:
                lines.append("Use --details to read the trajectory window values.")
    else:
        from .windows import window_report_lines

        lines = window_report_lines(result, details=details)
    lines.extend(_delivery_lines(result))
    if "execution" in result:
        lines.append(f"Execution: {result['execution']['state']}")
        if result["execution"].get("reason"):
            reason = result["execution"]["reason"]
            explanation = {
                "optional_windows_numerical_evidence_unresolved": "Some trajectory windows remain unresolved under the numerical policy.",
                "optional_windows_resource_limited": "Trajectory windows reached the resource limit.",
            }.get(reason, reason.replace("_", " "))
            lines.append(f"Reason: {explanation}")
        lines.append(f"Run: {result['run_id']}")
    return _format_report(lines, format, width)


def _format_report(lines, format, width, *, break_long_words=True):
    safe = ["".join(max(c, " ") for c in line) for line in lines]
    if format == "markdown":
        blocks = ["# " + safe[0]]
        in_list = False
        for line in safe[1:]:
            value = line.strip().replace("|", "\\|")
            if line.startswith("  "):
                if in_list:
                    blocks[-1] += "\n- " + value
                else:
                    blocks.append("- " + value)
                in_list = True
            elif value:
                blocks.append(value)
                in_list = False
        return "\n\n".join(blocks) + "\n"
    return (
        "\n".join(
            textwrap.fill(
                line,
                width=width,
                subsequent_indent="  ",
                break_long_words=break_long_words,
                break_on_hyphens=False,
            )
            for line in safe
        )
        + "\n"
    )
