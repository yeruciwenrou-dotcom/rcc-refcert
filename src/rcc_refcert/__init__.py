"""Structure-fair quantum circuit complexity bounds and reference certificates.

Locate the installed researcher guide and model proof worksheet with
`from rcc_refcert.guides import guide_directory`. Open AGENT_GUIDE.md and
MODEL_PROOF_OBLIGATION.md to work through your model, on your own or with
an AI agent. Start with the model-proof template and its model-proof-schema
using `rcc-refcert bound template`.
Recompute a complete evidence bundle with `rcc-refcert bundle verify FILE`
or verify_analysis_bundle. Recompute a saved scalar record with replay_record.
"""

from ._version import __version__
from .audit import (
    CaseAnalysis,
    DepthAgreement,
    ModelAnalysis,
    ReferenceSuite,
    audit_case,
    audit_model,
    audit_reference_suite,
)
from .bellman_choi import BellmanChoiCertificate, BellmanChoiReport, verify_bellman_choi
from .bounds import (
    bound_from_counts,
    bound_from_spectrum,
    plan_counts,
    plan_task_counts,
    prepare_effect_protocol,
    prepare_protocol,
    replay_record,
    with_reference_certificate,
)
from .bundle import (
    inspect_analysis_bundle,
    save_analysis_bundle,
    verify_analysis_bundle,
)
from .candidate import CandidatePreparation, prepare_bellman_choi
from .cases import CASES, CaseStudy, get_case
from .domination import DominationResult, minimum_domination_constant
from .fixed_point import linear_value_choi_envelopes
from .gain_cost import (
    ActionGainCost,
    GainCostReport,
    SyntaxGainCost,
    analyze_reference_gain_cost,
)
from .limits import (
    ComputationLimits,
    ResourceLimitError,
    check_certificate_budget,
    estimate_certificate_resources,
)
from .model import Action, FiniteControlModel, ModelValidationError, require_valid_model
from .reference_potential import (
    CertificateReport,
    ReferencePotentialCertificate,
    verify_reference_potential,
)
from .status import CheckOutcome, CheckResult, EvidenceLevel
from .weights import NumericalRangeError

__all__ = [
    "CASES",
    "Action",
    "ActionGainCost",
    "BellmanChoiCertificate",
    "BellmanChoiReport",
    "CandidatePreparation",
    "CaseAnalysis",
    "CaseStudy",
    "CertificateReport",
    "CheckOutcome",
    "CheckResult",
    "ComputationLimits",
    "DepthAgreement",
    "DominationResult",
    "EvidenceLevel",
    "FiniteControlModel",
    "GainCostReport",
    "ModelAnalysis",
    "ModelValidationError",
    "NumericalRangeError",
    "ReferencePotentialCertificate",
    "ReferenceSuite",
    "ResourceLimitError",
    "SyntaxGainCost",
    "__version__",
    "analyze_reference_gain_cost",
    "audit_case",
    "audit_model",
    "audit_reference_suite",
    "bound_from_counts",
    "bound_from_spectrum",
    "check_certificate_budget",
    "estimate_certificate_resources",
    "get_case",
    "inspect_analysis_bundle",
    "linear_value_choi_envelopes",
    "minimum_domination_constant",
    "plan_counts",
    "plan_task_counts",
    "prepare_bellman_choi",
    "prepare_effect_protocol",
    "prepare_protocol",
    "replay_record",
    "require_valid_model",
    "save_analysis_bundle",
    "verify_analysis_bundle",
    "verify_bellman_choi",
    "verify_reference_potential",
    "with_reference_certificate",
]
