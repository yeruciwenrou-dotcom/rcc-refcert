# Changelog

<a id="050"></a>

## 0.5.0rc12

RefCert 0.5 extends Reference-Contingent Complexity (RCC) workflows from
small-register studies to **noisy many-qubit quantum processors**, **general
physical and thermal references**, and **reusable experimental protocols**.

We developed and tested this release in experiments using **104 qubits on
Baihua** and **up to 54 qubits on Shenglian** through
[Quafu](https://quafu-sqc.baqis.ac.cn). We recorded over **7 million shots**
across the two experiments
([results](README.md#experiments-on-quantum-processors)). It lets you audit
reset budgets directly from raw counts, compare state series against thermal or
exact diagonal backgrounds, and carry verified models across acquisitions.

### Hardware-scale complexity bounds (up to 1,024 measured bits)

- **Audit pure-reset budgets directly from raw task counts.** Evaluate sparse
  joint histograms of up to **1,024 measured bits** with named or JSON-defined
  events (`builtin:even_parity_chain`, `builtin:exact_bitstring`,
  `builtin:ghz_z_support`, parity checks, conjunctions, and threshold
  conditions) using `bound counts`. Because applying the same noisy measurement
  to target and reference preserves the reset-budget bound, RefCert tests the budget without
  inverting a readout matrix, reports how much directional bias the margin can
  tolerate (weighting reference-arm bias by $2^k$ for a $k$-reset budget), and
  separates statistical endpoint coverage from physical model exclusion
  ([task-count workflow](docs/REPLAY_RESEARCH_INPUTS.md#test-a-reset-budget-and-reuse-its-definitions)).
- **Plan independent task allocations before acquisition.** `bound plan-tasks`
  (`plan_task_counts`) computes minimal target/reference task splits for a
  declared $k$-reset budget and tail risks, accounting for the $2^k$
  amplification of reference uncertainty ([task planning](docs/REPLAY_RESEARCH_INPUTS.md#plan-independent-tasks)).
- **Paired contrasts, fixed-weight mixtures, and binary readout calibration.**
  Compare matched preparations under independent pairs or time blocks
  (`paired_geometric_v1`, `paired_hoeffding_v1`), combine stratified groups
  with exact design weights and shared reference arms under a unified
  family-wise coverage bound (`stratified_task_geometric_v1`), or propagate
  finite-sample binary readout calibration from two known probes
  (`finite_binary_cp_v1`, assuming fixed sample sizes and i.i.d. shots within
  each series). Independent-task designs accommodate correlated shots within
  each task ([paired](docs/REPLAY_RESEARCH_INPUTS.md#compare-paired-event-rates),
  [stratified](docs/REPLAY_RESEARCH_INPUTS.md#mix-fixed-strata-and-reuse-reference-evidence),
  [calibration](docs/REPLAY_RESEARCH_INPUTS.md#propagate-finite-binary-readout-calibration)).
- **Experimental circuits and measurement protocols.** The new
  [experimental methods guide](docs/EXPERIMENTAL_METHODS.md) compares five
  hardware designs, works a 104-qubit five-reset budget back to its calibration
  requirement, and documents the
  [large-circuit protocol](docs/EXPERIMENTAL_METHODS.md#measuring-large-quantum-circuits),
  covering simultaneous-readout layout screening, threshold choice, task
  allocation, scoring two events on the same 104-bit shots, and fixed-width
  Shenglian controls.

### General physical and thermal references

- **Compare state series against thermal and exact diagonal backgrounds.**
  Import ket or density-matrix trajectories from NumPy `.npz` archives
  (`window import-series`) or Python (`reference_series_from_npz`,
  `density_series_request`, `diagonal_series_request`) to compare whole systems
  and subsystems against a supplied Gibbs thermal state or exact integer
  diagonal weights, or hold the target fixed while varying the reference
  temperature or weights ([state-series guide](docs/REPLAY_RESEARCH_INPUTS.md#compare-a-state-series-with-a-physical-reference)).
- **Decompose structural distance with explicit numerical diagnostics.**
  Reports give relative entropy, unsmoothed max-relative entropy, background
  reference charge, and the signed reference-transformation defect in bits
  alongside the uniform-reference RCC reading in R-structons, with CSV, JSON,
  and figure exports (SVG, PNG, PDF). Exact integer weights use exact support
  checks and adaptive-precision sign resolution; floating-point thermal
  references add low-temperature conditioning and support diagnostics. In CSV
  exports, separate status fields for relative entropy (`D_status`), unsmoothed
  max-relative entropy (`Dmax_status`), and the signed defect
  (`transfer_defect_status`) show which values remain resolved
  [near a spectrum boundary](docs/REPLAY_RESEARCH_INPUTS.md#replaying-near-a-spectrum-boundary).

### Reusable protocols and offline modeling guide

- **Offline modeling guide and proof worksheet.** Run `rcc-refcert guide` to
  locate the installed [modeling guide](docs/AGENT_GUIDE.md). Run
  `rcc-refcert --help` for the paths to both the guide and the
  [model proof worksheet](docs/MODEL_PROOF_OBLIGATION.md). Use
  `rcc-refcert bound template model-proof` to print the editable JSON template
  and `rcc-refcert bound template model-proof-schema` to print its schema.
  We also optimized the guide, worksheet, and templates for use with your own
  AI agent.
- **Plain-text definition libraries (`builtin:` and `--defs-dir`) and next-batch
  scaffolding.** Keep reusable model, reference, and event definitions as
  plain-text JSON files in a local `--defs-dir` directory alongside the
  installed `builtin:` seeds. RefCert expands and snapshots every definition
  with its SHA-256 digest inside each schema-6 `.rccbundle`, so updating your
  local library never alters historical replay. For schema-6 task-count
  bundles, `bundle scaffold-next` verifies the archived calculation and exports
  its reusable definitions into a fresh next-batch request, clearing prior task
  rosters, counts, bit mappings, and coverage declarations so new batches
  require their own evidence
  ([reuse a model](docs/AGENT_GUIDE.md#reuse-a-model-in-a-new-acquisition),
  [named definitions](docs/REPLAY_RESEARCH_INPUTS.md#declare-the-measured-event-by-name)).

### New physics and external-data examples

- **Equal-entropy states with different optimal costs.**
  [`examples/isoentropic_spectral_skew.py`](examples/isoentropic_spectral_skew.py)
  constructs two three-qubit targets with identical 2-bit entropy that require
  1 and 2 paid pure resets from a maximally mixed register at trace-distance
  tolerance 1/20.
- **Thermal references and quantum quenches.**
  [`examples/tfd_thermal_reference.py`](examples/tfd_thermal_reference.py)
  compares a thermal-field double marginal against its own and a colder Gibbs
  state; `examples/qutip_reference_quench.py`
  ([six-spin QuTiP quench guide](docs/REPLAY_RESEARCH_INPUTS.md#run-the-six-spin-qutip-example))
  tracks a six-spin transverse-field Ising quench under a Gibbs reference where
  a local Pauli flip leaves uniform-reference readings unchanged while shifting
  the thermal comparison.
- **Published hardware counts and Bell-test reader.** Packaged counts and
  script for comparing two preparations on
  [IBM Osaka (`pc001`)](docs/REPLAY_RESEARCH_INPUTS.md#compare-two-preparations-on-ibm-osaka),
  plus a SHA-256-verified reader script for the public
  [2015 Delft Bell archive](docs/REPLAY_RESEARCH_INPUTS.md#delft-bell-counts)
  (original `data.zip` obtained separately).
- **Tightened benchmarks and full-spectrum comparison.** Added the
  64-eigenvalue [full-spectrum comparison](docs/FINITE_DATA_STUDIES.md#full-spectrum-comparison)
  for the noisy six-qubit cluster state and the untouched-qubit marginal proof
  closing the `[4, 5]` cyclic-reset gap at tolerance 11/25
  ([why five slots are necessary](docs/COST_AND_WINDOWS.md#why-five-slots-are-necessary)).

### Reproducibility and compatibility

- **Dual-view replay and source-revision provenance.** Verification replays
  archived analyses under their recorded numerical policy and reports
  `fresh_result` alongside `historical_result`. Container schema-6 bundles
  preserve `producer.source_revision` across inspection and verification, and
  wheels and source distributions record their build commit in
  `rcc-refcert --version` ([record the software revision](docs/ANALYSIS_BUNDLES.md#record-the-software-revision)).
- **Backward compatibility.** RefCert still reads container schemas 1–5.
  For very weak correlations, a diagonal window analysis saved by 0.3 or
  0.4 may report zero where 0.5 resolves a positive value. In that case
  `bundle verify` can complete the new calculation and exit with code `1`
  because the historical result differs. Use the original version to
  reproduce the saved result ([window replay limits](docs/ANALYSIS_BUNDLES.md#complete-cost-and-window-workflows)).
  State-series and task-count bundles
  use **container schema 6** and require **0.5.0 or later** (`0.5.0rc12` for
  the current release candidate); see the
  [compatibility table](docs/ANALYSIS_BUNDLES.md).

<a id="040"></a>

## 0.4.0 (2026-11-28)

You can now plan a measurement around the preparation cost you want to rule
out and bound differences in RCC between states measured in the same classical
window.

- **Design a measurement and certify a lower bound.** Given a response or
  cost threshold and an expected hit rate, find the number of shots to take
  and which hit counts would certify that threshold. Use the same binary measurement on
  the target and reference, or supply a known reference response. The
  calculation can account for known false-positive and false-negative rates.
- **Compare window RCC from counts.** Use the counts for every outcome of a
  projective measurement to put confidence bounds on RCC in the measured
  classical window. With two states, the interval for their difference shows
  which has the higher reading whenever it excludes zero. For a containing
  quantum window, the measurement gives a lower bound for each state. If a
  projection retains only part of the sample, you can weight its contribution
  by the probability of retaining a shot.
- **Compare measurement settings and preparation programs.** With the default
  simulated counts for the noisy six-qubit cluster state, either local setting
  alone certifies at least one slot. Combining the two raises the lower bound to
  two slots. In the cooling study, a six-slot program is optimal for the full
  three-qubit target at trace-distance tolerance 1/50. Joint counts track the
  target and bath before and after the final refresh. Both studies accept raw
  counts or joint Qiskit readouts and can be recomputed from a shared bundle. The
  [IBM Vigo example](docs/FINITE_DATA_STUDIES.md#check-the-mapping-on-a-hardware-file)
  uses archived five-qubit counts to check which bit belongs to each qubit.
- **See which gain certificate supports a cost bound.** An empty or invalid
  certificate now gives a diagnostic for the submitted input. To try the
  automatic certificate as well, set `on_gain_failure` to `"auto"`. The
  report records the original diagnostic and the certificate actually used.
  Cost requests reject exact numbers with repeated signs. Terminal-state
  requests identify normalized trace distance as the required error measure.

Terminal reports give the circuit lower bound in atomic slots and the
calibrated one-shot reading in R-structons. For exact spectra they show how
spectral skew raises the unsmoothed information and how much smoothing removes. Exact binomial
analysis accepts up to 4,096 observations per sampled arm. Cooling reports
give target, bath, joint and correlation intervals at each stage. Window
exports now include global readings, partition correlations and the lower
bound after accounting for discarded shots. Use `cost analyze --plot` or
`--csv` on a trajectory. On `bound spectrum` and `bound counts`, use `--output`
to save the report. In a known-state or trajectory CSV, filter on
`kind == "subsystem"` for the subsystem rows exported by 0.3.0. Read the
calibrated value for every row from `reading_st_R` and its meaning from `kind`.

Cost comparisons now identify the model, complete target, tolerance and maximum
remaining saving for the program attaining the upper endpoint. In the
[half-erasure benchmark](docs/COST_AND_WINDOWS.md#build-a-half-erasure-channel),
the reachable states give an independent check on the optimal cost. Window reports
give the uniform reference, number of action classes and conversion to
R-structons. State-window and numerical-model inputs now require an integer
action-class count of at least two. Shared cost and state-window bundles
identify the software that calculated the saved result across versions.

Use 0.4.0 or later to verify the new finite-data bundles and cost requests that
specify `on_gain_failure`. The [compatibility table](docs/ANALYSIS_BUNDLES.md)
lists the earliest reader for each bundle.

## 0.3.0 (2026-11-15)

This release adds preparation-cost intervals and subsystem RCC complexity
profiles. It also extends the existing evidence-sharing tools to these new
workflows.

### New research capabilities

- **Bound the optimal preparation cost.** For exact diagonal-preserving models,
  combine a rigorous lower bound with the cost of a successful candidate
  program. Compare candidates for the same target and scan the allowed error.
  The reset and cooling examples show both matching bounds and open gaps;
  the cost includes the halt operation.
- **Compare subsystem complexity in pure and mixed states.** Use window RCC
  under a common reference and control bandwidth to compare states, separate
  local and correlation contributions, or follow a preparation step by step.
- **Adapt complete research examples.** Editable reset and cooling tasks and
  three state probes connect physical questions to calculations. The new
  workflow notebook, readable reports, CSV exports and optional plots support
  comparison and reuse. Matrix models can also be supplied for numerical
  candidate diagnostics.
- **Share and reverify the new workflows.** Save cost and window requests,
  inputs and results in complete analysis bundles. A recipient can recompute
  them and compare fresh evidence with the saved results, including numerical
  diagnostics and unresolved outcomes.

Start with the [cost and window guide](docs/COST_AND_WINDOWS.md) or the
[workflow notebook](RCC_Workflows_Quickstart.ipynb).

### Compatibility

- Existing model, reference-certificate and terminal-state interfaces remain
  available. Existing model/certificate bundles (container schema 1) remain
  readable and verifiable.
- New cost/window bundles use container schema 2. Recipients need **0.3.0 or
  later**; see the [recipient guide](docs/ANALYSIS_BUNDLES.md).
- For schema-1 numerical models with transitions between control blocks,
  [re-export the original model](docs/COST_AND_WINDOWS.md#numerical-models-and-candidate-diagnostics)
  to record edge directions explicitly.

The existing terminal-state bound route and frozen reference values retain
their meaning. The new cost workflow uses additional model and candidate
information to bound the preparation optimum. Reference-file producer metadata
now identifies version 0.3.0.

## 0.2.0 (2026-10-25)

This release connects custom-model certificate preparation, terminal-state
bounds and complete evidence sharing.

### Added

- **Certificate preparation.** Construct numerical Bellman–Choi (H.3)
  candidates for custom finite-control models, then verify them independently.
  Report unsupported, unresolved and resource-limited attempts explicitly.
- **Complete analysis bundles.** Save original model matrices, proof objects,
  numerical controls and bound requests. Inspect or reverify the bundle through
  the Python API or `rcc-refcert bundle` commands.
- **Fresh-versus-saved evidence.** Show recomputed constants beside historical
  results and explain whether the earlier result is still supported. Counts
  retain their original acquisition protocol and statistical event.
- **Editable examples.** Add alternating damping/pumping and cyclic noisy-reset
  workflows, guides and notebook steps for adapting and sharing calculations.

### Reliability and compatibility

- Apply resource checks before certificate verification, task binding and
  bundle import; keep diagnostics usable even for extreme resource requests.
- Check saved verification summaries against their proof objects and numerical
  controls. Preserve consistent failed or inconclusive results for diagnosis.
- Preserve existing output files and provide recovery hints for file errors.
  Explain the state-side RCC term, the full one-shot lower bound and the
  preparation optimum as distinct quantities.

Frozen reference values and bound-record v2 retain their numerical meaning.
Use the original package version for exact scalar replay of an older record;
complete bundles also support fresh model/certificate verification.

## 0.1.3 (2026-09-15)

Align the guides and worked examples with RCC manuscript version 4.

- Update the paired-reset explanation for Eq. (III.1) and the audit-record
  requirements in Appendix D.6.
- Add a runnable Bellman–Choi (H.3) certificate-to-bound example to the
  terminal-state guide and notebook.
- Clarify reference-dependent resource accounting, model qualifications and
  expected reference-check outcomes.

Numerical algorithms, calculated bounds and record schemas are unchanged.
Use 0.1.2 for exact scalar replay of records produced by that release.

## 0.1.2 (2026-09-12)

Add terminal-state complexity bounds from target spectra and measurement counts.

### Added

- Calculate cost lower bounds from complete exact spectra or predeclared
  fixed-projector counts, with conservative scalar enclosures.
- Bind counts to acquisition protocols; provide lossless JSON inputs, saved
  records, same-version replay, installed templates and a bounds notebook.
- Connect verified Bellman–Choi (H.3) and reference-potential (H.4)
  certificates to the bound calculator. Include an eight-output finite model
  with constructive one-slot witnesses.

### Reliability

- Refresh quickstart installations when the package version changes and keep
  canonical JSON/Markdown reports paired.
- Bind certificate matrices to records with a versioned numeric format and
  check matrix budgets before verification.
- Avoid an unused continuation after the last requested halting term, and
  preserve record generation and replay for extreme accepted exact inputs.

Existing reference values and expected outcomes are unchanged; reference
copies update their producer version.

## 0.1.1 (2026-09-06)

Improve numerical error accounting, support diagnostics and resource checks.

- Propagate matrix-assembly and solve errors into fixed-point audit results
  and reference-scaled constants. Distinguish fixed-model domination estimates
  from certificate upper bounds.
- Return `inconclusive` when precision or reference support is unresolved,
  rather than reporting a usable constant.
- Apply the caller's tolerance consistently; reject empty Kraus branches and
  codewords outside the supported numerical weight range.
- Check resource budgets before explicit enumeration or dense matrix assembly.

Reference values and expected outcomes are unchanged.

## 0.1.0 (2026-09-06)

Initial release: finite-control models and reference certificates for
structure-fair quantum circuit complexity.

- Define prefix-controlled quantum processes and compute code-weighted sums
  of terminating outputs, including models with nonhalting sectors.
- Check reference domination, verify Bellman–Choi and reference-potential
  certificates, and analyze local gain–cost conditions and prefix codes.
- Construct custom models through the Python API. Explore three reference
  cases and a paired-reset example with a one-slot RCC lower bound attained
  by an explicit preparation.
- Use readable reports and versioned JSON, frozen reference evidence, a guided
  notebook and a one-command quickstart. Reports identify numerical evidence,
  tolerances and unresolved checks.
- Install from a wheel or source distribution with Python 3.10–3.14;
  entry points are verified on Linux, Windows and macOS.

The [paper-to-code map](docs/PAPER_MAP.md) locates the implemented objects.
The [output contract](docs/OUTPUT_CONTRACT.md) and
[numerical conventions](docs/CONVENTIONS.md) describe how to read the results.
