"""Physical consistency of a common event measured against a uniform reference."""

from fractions import Fraction

from .contracts import COUNT_ORIGIN_LABELS, keys, text
from .scalar import InputError, decimal_string


def basis_evidence(request):
    mapping = request.get("measurement_equivalence")
    if mapping is None:
        return set()
    keys(
        mapping, {"basis_labels", "common_effect", "source"}, "measurement_equivalence"
    )
    labels = mapping["basis_labels"]
    if not isinstance(labels, list) or not labels:
        raise InputError(
            "measurement_equivalence.basis_labels needs the covered basis labels"
        )
    for field in ("common_effect", "source"):
        text(mapping[field], "measurement_equivalence." + field)
    return {text(label, "measurement_equivalence.basis_labels") for label in labels}


def qualifies_at_tolerance(width, k, epsilon):
    """Every target admits trace error <= 1 - 2**(-max(n-k, 0))."""
    m = max(0, width - k)
    gap = 1 - epsilon
    return not gap or (
        m < gap.denominator.bit_length() and gap.numerator << m <= gap.denominator
    )


def sufficient_budget_text(result):
    bound = result.get("all_target_error_upper")
    if bound is None:
        return "Every target has a preparation within this budget in the fixed-register model."
    return (
        f"Within this budget, every target admits a preparation at trace distance at most {bound}. "
        f"The stated tolerance is {result['epsilon']}."
    )


def _joint_endpoints(result):
    """Least restrictive common channel for the one-sided all-state test."""
    low = Fraction(result["observed_q"]["target"]["lower"])
    high = Fraction(result["observed_q"]["reference"]["upper"])
    a, b = (
        result["probe_error_intervals"][k] for k in ("false_positive", "false_negative")
    )
    if low <= high or (
        Fraction(a["upper"]) >= low and 1 - Fraction(b["upper"]) <= high
    ):
        # Equal responses or a reversed channel can satisfy the one-sided test.
        return None
    # Common-channel feasibility is already established. For positive slopes
    # the numerator of pT - M pR - D has slopes M-1+D and D in a,b.
    # Its minimum is attained at this corner, independently of the budget.
    al, bl = Fraction(a["lower"]), Fraction(b["lower"])
    slope = 1 - al - bl
    return (
        (low - al) / slope,
        (high - al) / slope,
        {"false_positive": str(al), "false_negative": str(bl)},
    )


def qualify_model(request, result, *, joint_channel=True):
    equivalent = basis_evidence(request)
    transfer = result.get("physical_transfer")
    budget = request["budget"]
    n, k = budget["width"], budget["max_resets"]
    if qualifies_at_tolerance(n, k, Fraction(result["epsilon"])):
        m = max(0, n - k)
        result["all_target_error_upper"] = (
            str(1 - Fraction(1, 1 << m)) if m <= 256 else f"1 - 2^(-{m})"
        )
        result["model_budget_status"] = "budget_suffices_for_all_targets"
        if transfer:
            transfer.update(
                decision="budget_suffices_for_all_targets", joint_coverage_at_least=None
            )
    if not transfer:
        return
    bases = {}
    for row in request["observations"]["tasks"]:
        if "measurement_basis" in row:
            basis = text(row["measurement_basis"], "task.measurement_basis")
            bases.setdefault(basis, []).append(
                {
                    "arm": row["arm"],
                    "task_id": row["task_id"],
                    "local_index": row["local_index"],
                }
            )
    conflicts = {}
    if len(bases) > 1 and not bases.keys() <= equivalent:
        conflicts["recorded_bases"] = bases
    witness = {}
    if request["schema_version"] == 1:
        lower, upper = result["target_lower"], result["reference_upper"]
    else:
        intervals = result["corrected_p"]
        lower = intervals.get("target", {}).get("lower")
        upper = intervals.get("reference", {}).get("upper")
        if joint_channel and lower is not None and upper is not None:
            pair = _joint_endpoints(result)
            if pair is None:
                lower = upper = None
            else:
                lower, upper, channel = pair
                witness["shared_channel"] = channel
    if lower is not None and upper is not None:
        spec = request["physical_transfer"]
        target = Fraction(lower) - Fraction(spec["target_bias_upper"])
        reference = Fraction(upper) + Fraction(spec["reference_bias_upper"])
        # Check target > 2**n * reference exactly, including very wide registers.
        ratio = target / reference if reference and target > 0 else None
        if target > 0 and (
            reference == 0 or (ratio.numerator.bit_length() > n and ratio > 1 << n)
        ):
            conflicts["all_state_bound"] = {
                **witness,
                "width": n,
                "target_lower_after_bias": str(target),
                "reference_upper_after_bias": str(reference),
            }
    if conflicts:
        transfer["model_conflicts"] = conflicts
        transfer["joint_coverage_at_least"] = None
        if result.get("model_budget_status") != "budget_suffices_for_all_targets":
            transfer["decision"] = "incompatible_model_evidence"
    elif (
        request["schema_version"] == 1
        and transfer["decision"] == "budget_excluded_under_supplied_evidence"
        and request["sampling"].get("analysis_timing") != "prospective"
        and not request["sampling"].get("frozen_method_source")
    ):
        transfer.update(decision="method_timing_required", joint_coverage_at_least=None)


def conflict_text(transfer):
    conflicts = transfer.get("model_conflicts", {})
    lines = []
    if "recorded_bases" in conflicts:
        groups = []
        for basis, rows in conflicts["recorded_bases"].items():
            row = rows[0]
            identity = (
                row["task_id"]
                if row["task_id"] is not None
                else f"index {row['local_index']}"
            )
            groups.append(
                f"{basis} ({len(rows)} task{'' if len(rows) == 1 else 's'}, including {row['arm']} {identity})"
            )
        lines.append(
            "Recorded measurement bases: "
            + ", ".join(groups)
            + ". Establish a common effective event for these tasks; the declared transfer does not cover their different bases."
        )
    if "all_state_bound" in conflicts:
        v = conflicts["all_state_bound"]
        lower = v.get(
            "target_lower_after_bias", v.get("target_lower_after_bias_and_tolerance")
        )
        if channel := v.get("shared_channel"):
            lines.append(
                "No shared readout channel satisfies the all-state bound. "
                f"Even the most favorable feasible channel has false-positive rate {channel['false_positive']} and false-negative rate {channel['false_negative']}."
            )
        upper = v["reference_upper_after_bias"]
        lo_text, hi_text = (
            decimal_string(Fraction(lower), 8),
            decimal_string(Fraction(upper), 8),
        )
        if v["width"] > 256 or Fraction(lo_text) <= Fraction(hi_text) * (
            1 << v["width"]
        ):
            lo_text, hi_text = lower, upper
        lines.append(
            f"The adjusted target lower endpoint {lo_text} exceeds 2^{v['width']} times the adjusted reference upper endpoint {hi_text}. Even an unrestricted state in this register must satisfy the common-effect bound. Check the reference, measurement and bias assumptions on the joint coverage event."
        )
    return lines


def nonexclusion_text(margin, net):
    """Explain a nonpositive net margin using the exact, unrounded endpoints."""
    if Fraction(margin) <= 0:
        return (
            "The statistical margin is already nonpositive before adjustment for "
            "measurement bias. This comparison cannot exclude the budget."
        )
    verb = "exactly exhausts" if Fraction(net) == 0 else "exceeds"
    return f"The supplied bias bound {verb} the positive statistical margin. The budget remains open."


def transfer_guidance(transfer, *, origin=None, retrospective=False, calibrated=False):
    """Next evidence needed after a conditional comparison, on its actual response layer."""
    steps = []
    if transfer["kind"] == "hypothetical":
        layer = (
            "residual bias after readout calibration"
            if calibrated
            else "directional measurement bias"
        )
        steps.append(
            f"The bias is a trial value. Obtain independent bounds on {layer} for this acquisition."
        )
    if origin in {"synthetic_fixture", "simulation"}:
        steps.append(
            "Repeat the comparison with measured target and reference counts from the device."
        )
    if retrospective:
        steps.append(
            "Fix the event, sampling method and tail risks prospectively and collect a new batch."
        )
    return steps


def count_origin_label(origin):
    return COUNT_ORIGIN_LABELS.get(origin, str(origin).replace("_", " "))


def report_sources(request):
    """Read declared sources for display separately from the scientific calculation."""
    if not request or request.get("schema") != "rcc-refcert.task-observation-request":
        return {}
    acquisition = request.get("acquisition", {})
    origin = acquisition.get("origin") or request["sampling"].get("origin")
    sources = {}
    if origin:
        sources["counts"] = " · ".join(
            part
            for part in (acquisition.get("device"), count_origin_label(origin))
            if part
        )
    if request.get("physical_transfer"):
        sources["transfer"] = request["physical_transfer"]
    return sources


def exclusion_text(transfer, sources, *, calibrated=False):
    """Keep the evidence supporting exclusion attached to the conclusion itself."""
    layer = "residual" if calibrated else "observed-response"
    key = (
        "weighted_p_to_model_bias_upper"
        if calibrated
        else "weighted_q_to_model_bias_upper"
    )
    bias = transfer[key]
    source = (sources or {}).get("transfer")
    condition = f"the declared weighted {layer} bias bound of {bias}"
    if source:
        condition += f' (source: "{source["bias_source"]}")'
    sentence = (
        f"Under {condition}, the comparison excludes this budget in the declared model."
    )
    if not source:
        sentence += (
            " Verify the bias evidence in the matching request or analysis bundle."
        )
    return sentence


def source_lines(sources, *, details=False, include_counts=True):
    if not sources:
        return []
    lines = (
        [f"Counts: {sources['counts']}."]
        if include_counts and "counts" in sources
        else []
    )
    transfer = sources.get("transfer")
    if transfer:
        lines.append(f"Bias bound as declared: {transfer['bias_source']}")
        if details:
            lines.extend(
                [
                    f"Directional bias bounds: target {transfer['target_bias_upper']}, reference {transfer['reference_bias_upper']}. Supplied failure probability: {transfer['failure_probability']}.",
                    f"Target binding: {transfer['target_source']}",
                    f"Reference binding: {transfer['reference_source']}",
                    f"Model qualification: {transfer['model_source']}",
                ]
            )
    return lines
