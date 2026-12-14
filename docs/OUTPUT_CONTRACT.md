# Output contract

Use the command's schema and evidence fields to interpret a result. Package
versions, JSON result versions and bundle-container versions identify
different objects. This guide covers the reference checks, terminal-state
bounds, shared bundles and [cost/window results](#workflow-results).

## Terminal and JSON modes

The `examples`, `example`, and `reproduce` commands default to reader-facing
text. `--format json` selects a stable machine-facing document:

| command | schema |
|---|---|
| `rcc-refcert examples --format json` | `rcc-refcert.case-list` |
| `rcc-refcert example NAME --format json` | `rcc-refcert.case-audit` |
| `rcc-refcert reproduce --format json` | `rcc-refcert.reference-suite` |

Each document carries `schema_version: 2`. Additive fields may appear within a
version; removing a field or changing its meaning requires a new version.

The standalone `examples/paired_reset_lower_bound.py --json` document uses
schema `rcc-refcert.paired-reset-lower-bound`, version `3`. It reports the
model declaration, endpoint gap, lower bound, feasible preparation, exact
fixed-model optimum, and certificate constants described below.

The `bound spectrum`, `bound counts`, `bound plan`, and `bound plan-tasks` commands offer text and JSON reports.
Successful `bound template`, `bound prepare-protocol` and `bound replay` runs
write JSON. For the last two, `--format` selects the format of input and
calculation errors (text by default). Their record contract is described
[below](#terminal-state-bound-records). Schema versions identify output formats
independently of the package version.

## Producer and source provenance

The reference-command results listed above, the paired-reset result, scalar
bound records (`rcc-refcert.bound-record`, `rcc-refcert.fixed-effect-record`),
and schema 2, 4, and 5 workflow or study records carry the software name and
package version in `producer`. For other commands, read the fields for that
output:

| Output | Identifying fields |
|---|---|
| Fixed-sample plan (`bound plan`) | `rcc-refcert.sampling-plan` v1, with the design goal, power and status |
| Independent-task plan (`bound plan-tasks`) | `rcc-refcert.task-count-plan-result` v1, with the endpoint policy, minimum task count under ideal responses, and target/reference allocations |
| Task-count observation result (`bound counts`) | `rcc-refcert.task-observation-result` v1–v4, with `request_sha256`, `analysis_state`, `evidence_layer` and `conclusion` (`producer` is recorded in the schema-6 bundle) |
| State-series reference result (`window analyze`) | `rcc-refcert.reference-analysis-result` v1–v3, with `request_sha256`, `analysis_state`, `numeric_policy` and `frames` (`producer` is recorded in the schema-6 bundle) |
| Frozen acquisition protocol | Normalized `protocol` and `protocol_sha256`, plus `arm_sha256` for a fixed effect |
| Terminal-state scalar replay | `rcc-refcert.replay` v2 for spectra or fixed projectors, v3 for fixed effects, with `matches` and the input digest |
| Terminal-state input or calculation error | `rcc-refcert.bound-error` v2, with the analysis state and message |

Wheels and source distributions carry their build commit. It takes precedence
over `RCC_REFCERT_SOURCE_REVISION`. An unstamped checkout can supply a full
40-character commit through that variable. Check `rcc-refcert --version` in
the environment that will run the calculation.

- Fresh reference commands and paired-reset reports include `provenance.repository`
  and `provenance.tested_revision` when the revision is known. Otherwise they
  omit `provenance`.
- Schemas 1, 2 and 6 record `producer.source_revision`, or `null` when unknown.
  Inspection identifies the original producer. In schema 6 the verification
  report also retains that producer. Record the verifier's version separately.
- Schemas 3–5 store the package name and version. Share the commit alongside
  the bundle.

See [recording the revision](ANALYSIS_BUNDLES.md#record-the-software-revision).

Canonical frozen evidence retains the stable `producer` identity but omits a
commit field. Its containing repository commit or release tag supplies that
version anchor without introducing a self-referential commit claim into the
tracked JSON.

## Artifact roles

For reference results, the top-level `artifact_role` distinguishes a newly computed result from the
canonical normalized evidence checked into the repository:

| artifact | `artifact_role` | purpose |
|---|---|---|
| CLI JSON and `generated_results/reference_suite.json` | `fresh-run-evidence` | complete numerical detail from the current execution |
| `results/reference_suite.json` and its installed package-resource copy | `canonical-frozen-evidence` | normalized regression evidence committed with the source tree and shipped in distributions |

The two files retain the same descriptive filename because they represent the
same scientific suite. Their schemas and `artifact_role` values make their
different evidentiary roles explicit to readers and automated consumers.

## Reader-facing reference results

The first summary line for a bundled case describes its declared case-level
reference role:

| label | meaning |
|---|---|
| `PASS` | every named check in the case is expected to pass and does pass |
| `EXPECTED ROUTE FAILURE` | a declared sufficient route fails as designed, while the case matches its reference expectations |
| `EXPECTED BOUNDARY` | the case reaches a declared mathematical boundary and matches its reference expectations |
| `MISMATCH` | at least one observed outcome differs from the declared reference outcome |

Individual check lines remain authoritative for what passed, failed, was
inconclusive, or was not applicable.

## Outcomes and expectations

Finite-control checks report `outcome` and `evidence` separately. A bundled case also records
`expected_outcome` and `matches_expectation`. This is how an intentional
failure of the local gain–cost test (H.70) remains machine-distinguishable
from an unexpected regression.

The complete case or suite result is summarized by
`matches_reference_expectations`. Consumers should use that field for the
bundled regression decision and retain individual outcomes for interpretation.

## Numerical values

JSON represents unavailable or non-finite scalars as `null`; fields such as
`constant_is_infinite` preserve the mathematical distinction where it matters.
Tolerances and residuals are carried either in the run parameters or alongside
their individual check.

Bellman–Choi (H.3) and reference-potential (H.4) certificate reports carry
these fields in both summary and detailed JSON:

| field | meaning |
|---|---|
| `candidate_constant` | the supplied H.3 constant or the original H.4 sum of initial coefficients times potentials |
| `constant` | the usable numerical upper constant, including its error budget; `null` unless the certificate passes |
| `constant_error_bound` | the reserved correction in a passing result; the estimated required correction for an inconclusive result when available |

The `constant-error-budget` check propagates one-sided local residuals through
the continuation dynamics. Its acceptance budget is `tol * max(1, candidate)`.
When a positive correction is needed, the returned constant reserves that
budget and rounds upward by one floating-point step. Matrix checks can pass
while this final check remains `inconclusive`. Consumers must inspect `outcome`
and use `constant` for a passing bound. See [CONVENTIONS.md](CONVENTIONS.md)
for the propagation method and its numerical evidence level.

The minimum reference-domination calculation (H.34) reports `constant_estimate`, `constant_error_estimate`,
`constant_upper_bound`, `reference_rank`, `reference_condition_number`, and
`message`. `constant` is the accepted point estimate, retained for API
compatibility; it is `null` when the checks are unresolved. An evaluated
candidate can remain in `constant_estimate` when reference scaling leaves
the result inconclusive. `constant_upper_bound` is always `null` for H.34;
H.3 and H.4 supply upper constants through their separate certificate reports.
The rank counts eigenvalues resolved above the numerical threshold.
If a small positive eigenvalue leaves support unresolved, `constant`,
`support_compatible`, and `constant_is_infinite` are all `null`. An infinite
constant requires a positive-mass witness in an established exact kernel.

The linear fixed-point calculation (H.2) reports `output_valid`, `assembly_error_estimate`, and
`output_error_estimate` alongside its solve diagnostics. Matrix assembly,
formation of `I-T`, the solve, and output multiplication enter the propagated
error estimate. An unresolved solve, invalid output, or output-error estimate
above `tol` makes H.2 and H.34 `inconclusive`, with no H.34 constant.
Finite-depth results and the computed output remain available.

H.34 then propagates the output error through reference whitening and checks
its own matrix and spectral roundoff. Its precision budget is
`tol * max(1, constant_estimate)`. The error estimates use conservative
working-precision allowances; the evidence level remains `numerical`.
Direct calls to `minimum_domination_constant` evaluate the supplied matrix.
Pass `input_error_estimate` to request this propagated precision check when
the matrix itself was computed approximately. A positive input error permits
perturbations outside the reference support. If the reference is not resolved
as full rank, this check returns `inconclusive`, with `constant` and
`support_compatible` both `null`. Omitting the input error or setting it to zero
retains the support diagnostics for the supplied matrix.

The local gain–cost analysis (H.6) reports `current_outcome` and
`suggested_outcome` for each syntax state.
Their `*_condition_satisfied` flags are true only for `pass`; a false flag can
mean `fail` or `inconclusive`. Gain and weighted-sum estimates are accompanied
by `reference_gain_upper`, `current_weighted_sum_upper`, and
`suggested_weighted_sum_upper`. Suggested lengths use the gain upper estimates.
The report's `constant` is available only when the current codewords pass.
`fixed_model_initial_constant` is the H.72 initial-envelope bound, which may
also be inspected when H.70 fails; it alone does not certify the current
program semidensity. Suggested codewords describe a separate re-encoded model.

The machine-facing JSON returned by the command retains computed finite
diagnostics. In the frozen structured result and Markdown report, a diagnostic
whose absolute value is at or below its stated tolerance is represented as
zero; the remaining finite scalars are stored to twelve significant digits.
Positive assembly, output, and constant error estimates are instead rounded
upward in units of the suite tolerance, preserving a positive allowance in
the frozen JSON. Fresh JSON retains the computed estimates.
Certificate upper constants and their error bounds instead round toward
positive infinity and are never discarded as sub-tolerance residuals. The
tolerance remains part of the result, and the command JSON supplies the
underlying computed values.

`--details` preserves each outcome while adding per-depth checks, certificate
residual summaries, control-wise gains, and suggested codewords.

## Exit codes

The reference-case and reproduction commands use:

| code | meaning |
|---:|---|
| `0` | bundled expectations and every requested frozen comparison match |
| `1` | a scientific expectation or requested frozen comparison differs |
| `2` | command-line input is invalid, a requested comparison file is missing, or a computation budget is exceeded |

`reproduce --check` compares the normalized suite structure and rendered
Markdown with the frozen evidence installed as package resources, so the
default check works outside a repository checkout. `reproduce --check PATH`
compares with another report and also checks a sibling `reference_suite.json`
when one is present. At canonical `results/reference_report.md` and
`reference_data/reference_report.md` locations, that sibling is required for
both relative and absolute paths. Custom Markdown report paths can be checked
alone. The quickstart and source-tree CI pass the checked-in
`results/reference_report.md` explicitly, keeping the repository copies under
direct regression. Both check forms are read-only. `reproduce --output PATH`
writes only to the explicit destination.

## Terminal-state bound records

Spectrum and fixed-projector calculations use `rcc-refcert.bound-record`,
version 2, and the `fresh-run-bound` artifact role. A general fixed-effect
calculation uses `rcc-refcert.fixed-effect-record`, version 1. A record preserves exact inputs, model declarations, calibration,
reference treatment, scalar enclosures, source hashes, and producer version.
`replay` recomputes the scalar result from the saved input. For a supported public producer release, it compares all fields except the producer version stamp and records both producer and receiver versions.

A completed zero bound exits 0. A report or supporting file that could not be
delivered exits 1. The scientific report remains available, and standard error
identifies the affected path. Rejected inputs, unsupported contracts, resource
limits, replay mismatches and incomplete calculations exit 2 for scalar bounds.

For task-count requests, `bound counts` can exit 0 with `analysis_state` set
to `partial`. For example, missing probes may leave the observed endpoints
available while the corrected endpoints remain unknown. Read the coverage
of each pair of endpoints, the `evidence_layer` and any `physical_transfer`
decision separately. Delivery failures and resource limits encountered
while processing a recognized task-count request exit 1. Errors before the
request is identified, such as an oversized input file, exit 2.
A successful replay establishes reproducibility of the recorded comparison.
The assumptions of the physical model still need independent support.

Deterministic spectrum records have no sampling confidence. Counts records
state the one-sided coverage under the declared sampling model. All process
bounds use the declared model premises. See
[Terminal-state bounds](TERMINAL_BOUNDS.md) for the complete input, arithmetic,
statistical, and replay contract.

## Complete analysis bundles

`bundle inspect` checks the stored records and their input bindings.
`bundle verify` reruns the calculation for that bundle type. For a model
certificate it also checks the model and proof matrices. Their
JSON reports use `rcc-refcert.bundle-inspection` and
`rcc-refcert.bundle-verification`. The record, archive and verification report each carry their own schema version.

| Calculation | Saved result | Bundle schema |
|---|---|---:|
| Model certificate, exact spectrum or fixed projector | Certificate and any associated `rcc-refcert.bound-record` v2 | 1 |
| Preparation cost or known-state window | `rcc-refcert.workflow-result` v1 | 2 |
| Target and reference effect counts | `rcc-refcert.fixed-effect-record` v1 | 3 |
| Complete projective readout | `rcc-refcert.pvm-window-record` v1 | 4 |
| Cluster or cooling study | `rcc-refcert.finite-study-record` | 5 |
| Task counts or a state series with a reference | `rcc-refcert.task-observation-result` or `rcc-refcert.reference-analysis-result` | 6 |

For each bundle type, the inspection and verification reports use the
same schema number as the container. See [reader compatibility](ANALYSIS_BUNDLES.md)
and [task decisions and thermal references](#task-decisions-and-thermal-references).

For a study, `same_version_replay` checks the recorded calculation and
`fresh_result` gives the current analysis. Cluster summaries identify the
strongest bound, tied witnesses, shared events and joint coverage. Cooling
records identify the verified upper-bound program and the resource limit
that stopped a search.

For schema-1 certificate bundles, stored-history validation requires a
nonempty check list. A passing report
must contain only passing checks, a finite nonnegative usable constant, and
finite nonnegative candidate and error diagnostics; its usable constant cannot
be below its candidate. These three values must have exact finite binary64
representations. The reserved error must equal the binary64 subtraction of
the usable constant and candidate, including its rounding; exact rational
addition of candidate and error need not recover the usable constant.
For H.3, the historical candidate must also equal the stored proof object's
`constant`. H.4 derives its candidate from a floating-point sum of coefficient
products; that source calculation is repeated during fresh verification,
where differences between numerical environments are assessed through the
usable constants. Inspection does not reexecute that verifier.
A non-passing report has no usable constant and must
include a check with its reported outcome. Contradictions are `invalid_input`
(exit `2`) before any fresh matrix verification. Consistent failed and
inconclusive reports remain valid diagnostic records. Container digests alone
do not establish these relationships.

The bundle commands have their own exit-code contract: `0` indicates successful
inspection or supported verification, `1` an unsupported or unresolved
verification result, `2` an input or output-file error, and `3` a computation
budget refusal. See [Analysis bundles](ANALYSIS_BUNDLES.md) for the complete
contract, historical-constant comparison and counts-event handling.

Resource-error JSON fields `estimate` and `limit`, and the fresh verification
report's `controls.limits`, retain integers through 256 bits. Larger values use
strings with the integer's bit length and an explicit `decimal expansion
omitted` marker. These are diagnostic summaries; resource comparisons continue
to use exact integers. A summary cannot be reused as a computation budget.
Stored analysis controls and scientific records keep
their exact representations and existing storage limits.

## Workflow results

Preparation-cost and known-state window analyses use `rcc-refcert.workflow-result`, schema version 1,
and bundle container version 2. Text, Markdown and JSON are views of the same
result. Human-readable labels do not change the JSON decision values.

| Field | Interpretation |
|---|---|
| `effective_request` | Complete inputs used for the calculation, including expanded recipes and saved controls |
| `digests` | Identity of the effective request and, for costs, its model, full target, reference and task |
| `evidence` | Exact rational cost evidence and/or numerical candidate and window-readout evidence |
| `execution` | Whether the requested computation completed, and any reason it stopped early |
| `decision` | Scientific conclusion supported by the available evidence |
| `run_id` | Identity of this execution, kept separate from the task identity |

Cost results place the endpoints, interval and candidate-overhead bounds in
`cost`. Exact rational evidence supports `certified_optimal` when endpoints
coincide, `certified_interval` when a gap remains, or `lower_bound_only` when
no supplied feasible candidate establishes an upper endpoint.
`numerical_analysis` records numerical candidate diagnostics;
`evidence_conflict` yields no valid interval. Candidate results retain their
own legality, distance and target-satisfaction fields.

Window results contain global and subsystem RCC complexity, the reference
scale and any bipartition decomposition. `window_analysis` denotes an
evaluated numerical profile; `numerical_unresolved` identifies unresolved
state-input checks. Exact state probabilities still produce numerical
logarithmic entropies.

The `cost analyze`, `window analyze` and `study analyze` exit codes describe execution:

| Code | Meaning |
|---:|---|
| 0 | Execution completed, including a reference series with some unresolved quantities |
| 1 | Partial execution or delivery, a reference-series resource limit, or a failed certificate inequality (`certificate_failed`). If the main report cannot be written after analysis, stdout carries the result and the paths of successful exports. |
| 2 | Invalid or unsupported input, including a malformed certificate (`invalid_input`), or an invalid output destination detected before analysis |
| 3 | Preflight resource limit outside the reference-series path |
| 130 | Interrupted execution |

A completed reference-series analysis can have `analysis_state=partial`.
Check the status of each quantity before using its value.
A successful run can report that a candidate misses the target or that the
optimal cost still lies between two distinct endpoints. Saved-result
comparisons use `rcc-refcert.cost-comparison`, schema version 1, and retain
whether the full tasks and tolerances match. See the
[workflow guide](COST_AND_WINDOWS.md#reports-limits-and-revalidation) for
resource behavior, output files and independent revalidation.

## Task decisions and thermal references

Use `historical_result` for the saved result and `fresh_result` for the
new calculation. The verification report identifies the
two calculations in `calculator_revision` and `current_calculator_revision`.

### Task counts

Read `evidence_layer` to identify what the data establish. A statistical
result gives endpoints for the declared sampling design. A budget exclusion
also reports the physical premises, net margin and coverage of the decision.

- **Sampling coverage.** For an independent-task reset test (`schema_version: 1`),
  the request fields `sampling.analysis_timing` and `sampling.frozen_method_source`
  declare when the method and both tail risks were chosen. In the result JSON,
  a retrospective or unverified-timing analysis leaves `joint_coverage_at_least`
  as `null` and records the status in `conclusion` (and, when omitted,
  `acquisition_evidence_required`).
- **Reset budget.** A `model_budget_status` of
  `budget_suffices_for_all_targets` means the budget covers every target
  at the given accuracy. See `all_target_error_upper` for the error bound.
- **Conflicting evidence.** The all-state check compares the bias-adjusted
  responses. Read the two endpoints in `target_lower_after_bias`
  and `reference_upper_after_bias` under
  `physical_transfer.model_conflicts.all_state_bound`.

For finite binary calibration (request v4), both arms must admit **one
shared channel**. Write $L,U$ for the observed target lower and reference
upper bounds, $a,b$ for the false-positive and false-negative rates, and
$M=2^n$ for the full register dimension. After the channel feasibility check,
$L\le U$ permits equal responses. When $L>U$, a reversed channel remains
possible if $a_U\ge L$ and $1-b_U\le U$.

In the remaining forward case, multiplying the gap against the all-state
bound by the positive channel slope gives an affine expression minimized
at $a_L,b_L$. Its sign determines compatibility. With $s=1-a_L-b_L$, a conflict requires

$$
(L-a_L)/s-d_T > M\big((U-a_L)/s+d_R\big).
$$

On conflict, `shared_channel` under `all_state_bound` records this corner.
Equality is compatible. The reset budget and preparation tolerance enter
the separate exclusion test.

[Interpret a reset budget and its coverage](REPLAY_RESEARCH_INPUTS.md#interpreting-a-reset-budget-and-its-coverage)

### State series

For a `partial_numeric` diagonal comparison, `D_status` and `Dmax_status`
identify the resolved quantities separately. For example, when $D$ underflows,
its CSV field remains empty and the finite $D_{\max}$ is retained.

Check support and numerical status separately for relative entropy,
max-relative entropy and the signed transfer defect. The CSV gives a
status for each quantity. For binary64 densities, each entropy has its
own error estimate. For exact diagonal weights, integer arithmetic
determines support and adaptive logarithm bounds determine the sign of
the defect. Read `transfer_defect_status` alongside its value.

[Compare a state series with a physical reference](REPLAY_RESEARCH_INPUTS.md#compare-a-state-series-with-a-physical-reference)
