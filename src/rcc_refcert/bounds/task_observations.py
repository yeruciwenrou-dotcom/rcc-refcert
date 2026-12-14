"""Task-level statistical allowance for paid pure resets on a fixed register."""

from decimal import Context, Decimal, localcontext
from fractions import Fraction

from .contracts import canonical_hash, keys, text
from .scalar import BudgetError, InputError, probability_text, rational, require_int

REQUEST = "rcc-refcert.task-observation-request"
RESULT = "rcc-refcert.task-observation-result"


def _lower_endpoint(values, risk):
    # Markov on the product and AM-GM on the task expectations give the
    # one-sided bound for independent tasks, even with different means.
    product = risk
    for value in values:
        product *= value
        if (
            max(product.numerator.bit_length(), product.denominator.bit_length())
            > 200_000
        ):
            raise BudgetError(
                "task geometric endpoint: exact product exceeds bit budget"
            )
    return geometric_lower_root(product, len(values))


def geometric_lower_root(product, n):
    """Round the n-th root downward on the archived 80-bit reporting grid."""
    if not product:
        return Fraction(0)
    scale = 1 << 80
    # Decimal proposes the grid point. Integer inequalities certify it, including equality.
    with localcontext(Context(prec=46)) as ctx:
        ratio = Decimal(product.numerator) / Decimal(product.denominator)
        guess = int(ctx.power(ratio, Decimal(1) / n) * scale)
    rhs = product.numerator << (80 * n)

    def fits(candidate):
        return candidate**n * product.denominator <= rhs

    if fits(guess) and not fits(guess + 1):
        return Fraction(guess, scale)
    lo, hi = 0, scale + 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if fits(mid):
            lo = mid
        else:
            hi = mid
    return Fraction(lo, scale)


def reset_factor(k, *, allow_zero=False):
    k = require_int(k, "max_resets", 0 if allow_zero else 1)
    # The portable workflow JSON contract allows integer fields up to 256 bits.
    if k >= 256:
        raise BudgetError(
            "reset budget factor exceeds the portable 256-bit integer budget"
        )
    return 1 << k


TASK_REVISION = 8


def _acquisition_view(request, result, *, revision):
    """Keep fixed-procedure endpoints when the acquisition evidence is incomplete."""
    sampling = request["sampling"]
    version = request["schema_version"]
    if (
        version == 1
        and "analysis_role" not in sampling
        and result["target_lower"] is not None
    ):
        missing = "acquired_event_mapping"
    elif (
        revision >= 7
        and version == 1
        and sampling.get("analysis_role") == "acquired_protocol"
        and result["joint_coverage_at_least"] is not None
        and sampling.get("analysis_timing") is None
        and not sampling.get("frozen_method_source")
    ):
        missing = "frozen_method_and_tail_risks"
    elif (
        version == 2
        and "method_timing" not in sampling
        and result["confidence_interval"] is not None
    ):
        missing = "analysis_method_timing"
    elif version == 3 and result["conclusion"] == "retrospective_fixed_procedure":
        # The archived timing may be superseded by the original acquisition protocol.
        missing = "acquisition_protocol_for_declared_timing"
    else:
        return result
    coverage_field = "coverage_at_least" if version == 2 else "joint_coverage_at_least"
    return {
        **result,
        coverage_field: None,
        "conclusion": "acquisition_qualification_unverified",
        "acquisition_evidence_required": missing,
    }


def analyze_task_observations(request):
    return _analyze_tasks(request, revision=TASK_REVISION)


def _analyze_tasks(request, *, revision):
    version = request.get("schema_version")
    if version == 4:
        from .finite_calibration import calibrated_observations

        result = calibrated_observations(request)
    elif version == 3:
        from .stratified_observations import stratified_observations

        result = stratified_observations(request)
    elif version == 2:
        from .paired_observations import paired_observations

        result = paired_observations(request)
    else:
        result = reset_observations(request)
    result = _acquisition_view(request, result, revision=revision)
    if version == 1:
        _observed_transfer(request, result)
    if version in (1, 4):
        from .measurement_evidence import qualify_model

        qualify_model(request, result, joint_channel=revision >= 8)
    result.pop("hardware_cost_certificate_issued", None)
    transfer = result.get("physical_transfer") or {}
    if transfer.get("decision") == "budget_excluded_under_supplied_evidence":
        layer = "conditional_model_exclusion"
    elif version == 4 and result.get("calibrated_joint_coverage_at_least") is not None:
        layer = "calibrated_p_statistical_margin"
    elif version == 2 and result.get("coverage_at_least") is not None:
        layer = "paired_design_interval"
    elif version == 3 and result.get("joint_coverage_at_least") is not None:
        layer = "stratified_design_bounds"
    elif (
        version == 1
        and result.get("joint_coverage_at_least") is not None
        or (version == 4 and result.get("observed_joint_coverage_at_least") is not None)
    ):
        layer = "observed_q_statistical_margin"
    else:
        layer = "descriptive"
    result["evidence_layer"] = layer
    if layer == "conditional_model_exclusion":
        result["premise_responsibility"] = (
            "supplied target, reference, effective measurement and model evidence for this acquisition"
        )
    return result


def reset_observations(request):
    # Imported here to keep the workflows package independent during startup.
    from ..workflows.task_counts import verify_task_observations
    from ..workflows.task_definitions import check_reset_definitions

    keys(
        request,
        {"schema", "schema_version", "observations", "budget", "sampling"},
        "task observation request",
        {"physical_transfer", "acquisition", "measurement_equivalence"},
    )
    if (
        request["schema"] != REQUEST
        or require_int(request["schema_version"], "schema_version") != 1
    ):
        raise InputError("unsupported task observation request version")
    budget = keys(
        request["budget"],
        {"model", "width", "max_resets", "target_id", "epsilon"},
        "budget",
        {"reference_floor", "reference"},
    )
    k = budget["max_resets"]
    factor = reset_factor(k, allow_zero=True)
    width = require_int(budget["width"], "width", 1)
    check_reset_definitions(budget, width)
    target = text(budget["target_id"], "budget.target_id")
    epsilon = rational(budget["epsilon"], "epsilon")
    if not 0 <= epsilon <= 1:
        raise InputError("epsilon must be in [0,1]")
    sampling = keys(
        request["sampling"],
        {
            "method",
            "target_risk",
            "reference_risk",
            "independent_fixed_tasks",
        },
        "sampling",
        {
            "event_selection_mode",
            "selection_source",
            "reference_pairing_basis",
            "analysis_role",
            "analysis_timing",
            "frozen_method_source",
        },
    )
    if sampling.get("frozen_method_source") is not None:
        text(sampling["frozen_method_source"], "sampling.frozen_method_source")
    if sampling["method"] != "task_geometric_v1":
        raise InputError("unsupported task observation method")
    independent = sampling["independent_fixed_tasks"]
    mode = sampling.get("event_selection_mode", "exploratory")
    if type(independent) is not bool or mode not in ("prespecified", "exploratory"):
        raise InputError("declare independent_fixed_tasks and event_selection_mode")
    role = sampling.get("analysis_role", "acquired_protocol")
    if role not in ("acquired_protocol", "counterfactual_mapping"):
        raise InputError("unknown sampling.analysis_role")
    if mode == "prespecified" or "selection_source" in sampling:
        text(sampling.get("selection_source"), "sampling.selection_source")
    pairing = text(
        sampling.get("reference_pairing_basis", "undeclared"), "reference_pairing_basis"
    )
    if pairing not in (
        "same_batch_same_basis",
        "reused_or_different_basis",
        "undeclared",
    ):
        raise InputError("unknown reference_pairing_basis")
    risks = [rational(sampling[k], k) for k in ("target_risk", "reference_risk")]
    if min(risks) <= 0 or sum(risks) >= 1:
        raise InputError("tail risks must be positive with sum below one")
    observations = request["observations"]
    if (
        isinstance(observations, dict)
        and isinstance(observations.get("tasks"), list)
        and len(observations["tasks"]) > 8192
    ):
        raise BudgetError("at most 4096 tasks per arm")
    data = verify_task_observations(observations)
    if sum(len(r["bits_lsb_first"]) for r in data["bit_mapping"]["registers"]) > width:
        raise InputError("measured wires exceed model width")
    values = {"target": [], "reference": []}
    for row in data["tasks"]:
        values[row["arm"]].append(Fraction(row["hits"], row["shots"]))
    if any(len(arm) > 4096 for arm in values.values()):
        raise BudgetError("at most 4096 tasks per arm")
    request_hash = canonical_hash(request)
    means = {k: sum(v) / len(v) for k, v in values.items()}
    if any(v.denominator.bit_length() > 8192 for v in means.values()):
        raise BudgetError("exact mean exceeds rational output budget")
    point = means["target"] - epsilon - factor * means["reference"]
    if point.denominator.bit_length() > 8192:
        raise BudgetError("exact point margin exceeds rational output budget")
    result = {
        "schema": RESULT,
        "schema_version": 1,
        "request_sha256": request_hash,
        "analysis_state": "complete",
        "quantity": "observed_q_one_reset_allowance"
        if k == 1
        else "observed_q_reset_budget_allowance",
        "model": "paid_pure_reset_v1",
        "width": width,
        "output": "unconditional_normalized_state",
        "free_pure_ancillas": False,
        "postselection": False,
        "initial_reference": "uniform",
        "free_operations": "unital_CPTP_fixed_width",
        "cost_unit": "paid_single_qubit_pure_reset",
        "target_id": target,
        "budget_quantifier": "fixed_or_pathwise",
        "max_resets": k,
        "epsilon": str(epsilon),
        "reference_factor": factor,
        "reference_pairing_basis": pairing,
        "estimand": "equal_task_mean_expectation_per_arm",
        "event_selection_mode": mode,
        "independent_fixed_tasks_declared": independent,
        "selection_source": sampling.get("selection_source"),
        "task_counts": {k: len(v) for k, v in values.items()},
        "task_mean": {k: str(v) for k, v in means.items()},
        "point_margin": str(point),
        "target_risk": str(risks[0]),
        "reference_risk": str(risks[1]),
        "target_lower": None,
        "reference_upper": None,
        "statistical_margin": None,
        "joint_coverage_at_least": None,
        "conclusion": "descriptive_only",
        "hardware_cost_certificate_issued": False,
        "physical_requirements": [
            "applicable_fixed_width_model_without_free_pure_ancillas_or_postselection",
            "bind_observed_mean_to_target",
            "common_effective_measurement_or_bounded_transfer",
            f"independent_weighted_bias_dT_plus_{factor}dR_strictly_below_margin",
        ],
    }
    if mode == "prespecified" and independent:
        lower = _lower_endpoint(values["target"], risks[0])
        upper = 1 - _lower_endpoint([1 - x for x in values["reference"]], risks[1])
        margin = lower - epsilon - factor * upper
        result.update(
            target_lower=str(lower),
            reference_upper=str(upper),
            statistical_margin=str(margin),
            joint_coverage_at_least=str(1 - sum(risks)),
            conclusion="positive_statistical_allowance"
            if margin > 0
            else "budget_not_excluded",
        )
    if "analysis_role" in sampling:
        result["analysis_role"] = role
    if role == "counterfactual_mapping":
        result["fixed_procedure_coverage_at_least"] = result["joint_coverage_at_least"]
        result["joint_coverage_at_least"] = None
        result["conclusion"] = "counterfactual_mapping_comparison"
    if k >= width:
        result["model_budget_status"] = "budget_suffices_for_all_targets"
    if "reference_floor" in budget:
        floor = keys(
            budget["reference_floor"],
            {"independent_lower_bound", "source"},
            "budget.reference_floor",
        )
        r_min = rational(
            floor["independent_lower_bound"], "reference_floor.independent_lower_bound"
        )
        source = text(floor["source"], "reference_floor.source")
        if not 0 <= r_min <= 1:
            raise InputError("reference_floor.independent_lower_bound must be in [0,1]")
        result["reference_floor"] = {
            "independent_lower_bound": str(r_min),
            "source": source,
            "precludes_exclusion_by_event": factor * r_min >= 1 - epsilon,
        }
    return result


def _observed_transfer(request, result):
    """Qualify a comparison of observed response q with a fixed-register model."""
    from .finite_calibration import _transfer

    acquisition = request.get("acquisition")
    if acquisition is not None:
        keys(
            acquisition,
            {"id", "origin", "device", "period", "measurement"},
            "acquisition",
        )
        for key in ("id", "device", "period", "measurement"):
            text(acquisition[key], f"acquisition.{key}")
        if acquisition["origin"] not in ("observed_counts", "synthetic_fixture"):
            raise InputError(
                "acquisition.origin must be observed_counts or synthetic_fixture"
            )
    timing = request["sampling"].get("analysis_timing")
    if timing not in (None, "prospective", "retrospective"):
        raise InputError(
            "sampling.analysis_timing must be prospective or retrospective"
        )
    if timing == "retrospective" and result["joint_coverage_at_least"] is not None:
        result["joint_coverage_at_least"] = None
        result["conclusion"] = "retrospective_fixed_procedure"
    scope = canonical_hash(
        {
            key: request[key]
            for key in (
                "observations",
                "budget",
                "sampling",
                "acquisition",
                "measurement_equivalence",
            )
            if key in request
        }
    )
    result["physical_transfer_scope_sha256"] = scope
    factor = result["reference_factor"]
    risk = Fraction(result["target_risk"]) + Fraction(result["reference_risk"])
    spec = request.get("physical_transfer")
    transfer = _transfer(spec, scope, factor, risk, response="observed_q")
    result["physical_transfer"] = transfer
    if transfer is None:
        return
    floor = result.get("reference_floor")
    margin = result["statistical_margin"]
    net = (
        None
        if margin is None
        else Fraction(margin) - Fraction(transfer["weighted_q_to_model_bias_upper"])
    )
    transfer["net_margin"] = None if net is None else str(net)
    if result.get("model_budget_status") == "budget_suffices_for_all_targets":
        decision = "budget_suffices_for_all_targets"
    elif result["joint_coverage_at_least"] is None:
        decision = (
            "method_timing_required"
            if result.get("acquisition_evidence_required")
            == "frozen_method_and_tail_risks"
            else "acquisition_qualification_required"
        )
    elif floor and (
        floor["precludes_exclusion_by_event"]
        or Fraction(floor["independent_lower_bound"])
        > Fraction(result["reference_upper"]) + Fraction(spec["reference_bias_upper"])
    ):
        decision = "reference_floor_blocks_exclusion"
    elif net <= 0:
        decision = "budget_not_excluded"
    elif transfer["kind"] == "hypothetical" or (
        acquisition and acquisition["origin"] == "synthetic_fixture"
    ):
        decision = "positive_conditional_scenario"
    elif (
        acquisition is None
        or result["reference_pairing_basis"] != "same_batch_same_basis"
    ):
        decision = "batch_or_reference_evidence_required"
    else:
        decision = "budget_excluded_under_supplied_evidence"
        transfer["joint_coverage_at_least"] = str(
            1 - risk - Fraction(transfer["external_failure_probability"])
        )
    transfer["decision"] = decision


def render_task_observations(result, *, details=False, origin=None, sources=None):
    from .measurement_evidence import exclusion_text, nonexclusion_text, source_lines
    from .scalar import response_percent_label, signed_margin_text

    if result.get("schema_version") == 4:
        from .finite_calibration import render_calibrated

        return render_calibrated(result, details=details, sources=sources)
    if result.get("schema_version") == 3:
        from .stratified_observations import render_stratified

        return render_stratified(result, details=details)
    if result.get("schema_version") == 2:
        from .paired_observations import render_paired

        return render_paired(result, details=details)
    k = result["max_resets"]
    resets = "one paid pure reset" if k == 1 else f"{k} paid pure resets"
    nt, nr = result["task_counts"]["target"], result["task_counts"]["reference"]
    lines = [
        f"Preparation budget for {result['target_id']}: at most {resets} on every path.",
        f"Equal weight per task: {nt} target task{'' if nt == 1 else 's'}, {nr} reference task{'' if nr == 1 else 's'}.",
    ]
    lines.extend(source_lines(sources, details=details))
    floor = result.get("reference_floor")
    blocked = floor is not None and floor["precludes_exclusion_by_event"]
    counterfactual = result.get("analysis_role") == "counterfactual_mapping"
    sufficient = result.get("model_budget_status") == "budget_suffices_for_all_targets"
    if counterfactual:
        lines.insert(0, "Counterfactual bit mapping on the same acquired counts.")
    if sufficient:
        from .measurement_evidence import sufficient_budget_text

        lines.append(sufficient_budget_text(result))
    if blocked:
        lines.append(
            f"The supplied deterministic reference floor ({floor['independent_lower_bound']}, {floor['source']}) precludes exclusion with this event and tolerance."
        )
    if result["statistical_margin"] is None:
        means = result["task_mean"]
        lines.append(
            f"Observed task means: target {means['target']}, reference {means['reference']}. Point margin: {signed_margin_text(Fraction(result['point_margin']), places=3)} percentage points."
        )
        lines.append(
            "These are observed means. A confidence bound requires an event chosen in advance and a fixed set of independent tasks."
        )
    else:
        margin = Fraction(result["statistical_margin"])
        if margin <= 0 and not (sufficient or blocked or counterfactual):
            lines.append(
                f"These data do not rule out preparations using at most {resets} on every path."
            )
        lines.append(
            f"Observed statistical allowance: {signed_margin_text(margin, places=3)} percentage points."
        )
        lines.append(
            "This margin is the target lower endpoint minus the preparation tolerance "
            f"and {result['reference_factor']} times the reference upper endpoint."
        )
        if margin < -1:
            lines.append(
                f"The reference weight of {result['reference_factor']} and tolerance "
                f"of {result['epsilon']} allow this difference to fall below -100 percentage points."
            )
        coverage = result["joint_coverage_at_least"]
        if coverage is not None:
            lines.append(
                f"Joint coverage of the target and reference endpoints under the declared sampling design: at least {probability_text(coverage)} ({coverage})."
            )
        elif result["conclusion"] == "retrospective_fixed_procedure":
            lines.append(
                "The method was applied retrospectively. Acquisition coverage is unassigned."
            )
        if (
            result.get("acquisition_evidence_required")
            == "frozen_method_and_tail_risks"
        ):
            lines.append(
                "Coverage for this acquisition is unassigned. Record whether the method "
                "and both tail risks were fixed before acquisition in sampling.analysis_timing "
                "or cite the dated protocol in sampling.frozen_method_source."
            )
        elif "acquisition_evidence_required" in result:
            lines.append(
                "Current acquisition coverage: unverified. Check the acquisition protocol, then set sampling.analysis_role to indicate whether this mapping was used for acquisition or added for comparison."
            )
        elif counterfactual:
            lines.append(
                "These endpoints show how changing the mapping affects the same counts. The acquisition has no assigned coverage under this alternative mapping."
            )
        elif blocked:
            lines.append(
                "Review the supplied floor and acquisition evidence before interpreting the observed allowance."
            )
        elif sufficient:
            lines.append(
                "Use the observed margin to check the measurements against the model."
            )
        elif (
            coverage is not None
            and margin > 0
            and result.get("physical_transfer") is None
        ):
            lines.append(
                f"The allowance is the available bias budget. To exclude preparations using at most {resets} on every branch, establish the model and target/reference assignments for this batch, a common effective measurement, and an independent directional bias bound dT + {result['reference_factor']}*dR strictly below the unrounded allowance."
            )
        elif coverage is not None and margin <= 0:
            if Fraction(result["point_margin"]) > 0:
                lines.append(
                    "The point margin is positive; more independent tasks may improve precision."
                )
            else:
                lines.append(
                    "The observed contrast is insufficient; check the event and reference pairing."
                )
    if result["reference_pairing_basis"] == "undeclared":
        lines.append(
            "The sampling record leaves the reference pairing unspecified. Check for drift between the two arms."
        )
    elif result["reference_pairing_basis"] == "reused_or_different_basis":
        lines.append(
            "The reference was reused or measured in a different basis. Include its transfer to the target measurements in the bias bound."
        )
    transfer = result.get("physical_transfer")
    if transfer:
        if transfer["net_margin"] is not None:
            net = signed_margin_text(Fraction(transfer["net_margin"]))
            lines.append(
                f"Net margin after subtracting the observed-response bias bound: {net} percentage points."
            )
        decision = transfer["decision"]
        if decision == "budget_excluded_under_supplied_evidence":
            lines.append(
                exclusion_text(transfer, sources)
                + f" Joint coverage for the budget decision is at least {probability_text(transfer['joint_coverage_at_least'])}."
            )
        elif decision == "budget_not_excluded":
            lines.append(
                nonexclusion_text(result["statistical_margin"], transfer["net_margin"])
            )
        elif (
            decision == "acquisition_qualification_required"
            and result["conclusion"] == "retrospective_fixed_procedure"
        ):
            lines.append(
                "The retrospective margin cannot exclude the budget for this acquisition."
            )
        else:
            lines.append(
                {
                    "incompatible_model_evidence": "The model evidence is inconsistent. Budget exclusion is suspended.",
                    "method_timing_required": "Identify the acquisition protocol that froze the event, method and tail risks before measurement.",
                    "reference_floor_blocks_exclusion": "The supplied reference floor rules out exclusion with this event or exceeds the bias-adjusted reference upper endpoint. Reconcile the reference evidence.",
                    "positive_conditional_scenario": "The assumed conditions give a positive net margin.",
                    "batch_or_reference_evidence_required": "Bind the evidence to the acquisition and establish the same-batch, same-basis reference.",
                    "acquisition_qualification_required": "Budget exclusion requires a verified acquisition mapping, fixed independent tasks and a prespecified event, method and tail risks.",
                    "budget_suffices_for_all_targets": "The stated budget suffices at the requested accuracy.",
                }[decision]
            )
    if transfer:
        from .measurement_evidence import conflict_text, transfer_guidance

        lines.extend(conflict_text(transfer))
        if transfer["decision"] in {
            "positive_conditional_scenario",
            "method_timing_required",
            "acquisition_qualification_required",
            "batch_or_reference_evidence_required",
        }:
            if (
                origin is None
                and transfer["decision"] == "positive_conditional_scenario"
                and transfer["kind"] == "external_bound"
            ):
                origin = "synthetic_fixture"
            lines.extend(
                transfer_guidance(
                    transfer,
                    origin=origin,
                    retrospective=result["conclusion"]
                    == "retrospective_fixed_procedure",
                )
            )
    if details:
        for key in ("target_lower", "reference_upper", "epsilon", "statistical_margin"):
            value = result[key]
            if value is None:
                lines.append(f"{key}: unavailable")
            elif key == "statistical_margin":
                lines.append(
                    f"{key}: {value} ({signed_margin_text(Fraction(value))} percentage points)"
                )
            else:
                lines.append(
                    f"{key}: {value} (about {response_percent_label(value, 8)}%)"
                )
        for key in ("reference_pairing_basis", "request_sha256"):
            lines.append(f"{key}: {result[key]}")
    return "\n".join(lines) + "\n"
