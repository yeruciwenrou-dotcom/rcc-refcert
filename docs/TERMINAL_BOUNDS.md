# Quantum circuit complexity bounds from terminal states

The `bound` command and `rcc_refcert.bounds` API calculate a quantum circuit
complexity lower bound for state preparation, measured in atomic resource
slots. Supply the model's reference and cost assumptions. For the target,
use an exact spectrum or hits from a measurement fixed before acquisition.
The fixed-effect design accepts matching target and reference counts, or a
known reference response. The
[scientific scope](SCIENTIFIC_SCOPE.md#from-state-information-to-process-cost)
explains how reference consistency, faithful transcription and reference
admissibility qualify the resulting cost bound.

To check a complete preparation program and combine exclusion with a feasible
upper endpoint, use the [cost workflow](COST_AND_WINDOWS.md#a-complete-cost-task).
The spectrum and counts routes in this guide provide lower bounds from
terminal-state evidence.

## First calculation

Use your installed interpreter or the one from the [source quickstart](../README.md#install-from-source).
For Windows PowerShell 5.1 redirection, see the [target-spectra quickstart](../README.md#target-spectra-projector-counts-and-finite-sample-windows).
`--output` writes the report directly in UTF-8.

```bash
python -m rcc_refcert bound template spectrum > spectrum.json
python -m rcc_refcert bound spectrum spectrum.json
python -m rcc_refcert bound spectrum spectrum.json --format json > bound.json
python -m rcc_refcert bound replay bound.json
```

The template gives an integer-slot lower bound of **one**. The JSON file
preserves the inputs and result for the final replay command. Templates are
installed package resources; to work outside the checkout, use the full path
to the installed interpreter. The equivalent Python interface is:

```python
from rcc_refcert.bounds import load_template, bound_from_spectrum, render_record

request = load_template("spectrum")
result = bound_from_spectrum(request)
print(render_record(result))
```

[RCC_Bounds_Quickstart.ipynb](../RCC_Bounds_Quickstart.ipynb) walks through
tolerance changes, a pure target, certificate binding, protocol declaration,
counts and replay.
Follow the [Jupyter setup](../README.md#jupyter-notebook) to install the
optional dependencies and register **Python (rcc-refcert)** with the same
interpreter that runs the package.

### Equal entropy, different one-shot complexity evidence

Fix the three-qubit reference at $I/8$ and the trace-distance radius at $1/20$.
Both spectra below have entropy 2 bits and relative entropy 1 bit. The second
has a more populated leading eigenstate. Its spectral skew
$S(\rho)-H_{\min}(\rho)$ adds one bit to the unsmoothed one-shot information.

```python
from rcc_refcert.bounds import spectral_information

for spectrum in (["1/4"] * 4 + [0] * 4, ["1/2"] + ["1/8"] * 4 + [0] * 3):
    terms = spectral_information(spectrum, 8, "1/20").as_dict()
    print(terms["spectral_skew_bits"]["lower"], terms["information_bits"]["lower"])
```

After smoothing, the two readings are about 0.925999 and 1.847997 bits. At
$\Gamma_R=2$, one R-structon represents one bit, so these numbers also give
the calibrated one-shot readings in $\mathrm{st}_R$. To obtain a bound in
atomic slots, the preparation task supplies the transcription and reference
overheads for the cost inversion.

## Model and exact-input contract

Declare the reference dimension, the number of distinct physical atomic
action classes, exact-transcription constants, a reference-domination upper
constant and their sources. Counting syntax actions alone does not establish
the physical action count. The calculator uses a uniform reference
on the declared ideal support and normalized trace distance. Process bounds use
exact transcription. The fixed-effect acquisition can include a known binary
readout channel as described below.

Use integers, decimal or rational strings, `fractions.Fraction`, or
`decimal.Decimal`. Python binary floats are rejected by the scalar input API.
JSON decimal tokens are parsed directly as `Decimal`, preserving their written
value. Duplicate keys, nonfinite values and unknown fields are rejected.
Supply exactly the declared number of eigenvalues, including zeros; the
spectrum must be nonnegative and sum to one exactly. No normalization or
uncertified matrix eigensolver is silently inserted.

For a uniform reference of dimension $d_R$, trace-distance tolerance $\epsilon$,
and decreasing target eigenvalues with cumulative sums $S_k$, the normalized
trace-distance smoothing problem has cap

$$
t_\epsilon=\max\left\lbrace \frac{1}{d_R},
\max_{1\le k\le d_R}\frac{S_k-\epsilon}{k}\right\rbrace,
\qquad I_\epsilon=\log_2(d_R t_\epsilon).
$$

The implementation solves this scalar problem with exact rational arithmetic.
It also returns an active prefix rank and mass, the relative entropy,
the skew and smoothing loss. The direct information value drives the bound;
subtracting nearly equal displayed diagnostics does not drive the calculation.
This is Theorem A.1 of the
[V5 paper](https://arxiv.org/abs/2509.18205v5), with normalized-state
trace-distance smoothing. The
[state-to-cost explanation](SCIENTIFIC_SCOPE.md#from-state-information-to-process-cost)
relates this one-shot value to the state-side RCC leading term and the
all-path preparation-cost guarantee.

With $\Gamma_R$ distinct physical atomic action classes (bandwidth
$g=\log_2\Gamma_R$), exact-transcription constants $a\ge 0$ and $\gamma\ge 0$
(`gamma_bits`), reference-domination upper constant $C_U\ge 1$, overhead
$\beta=\gamma+\log_2 C_U$, and cost $L$ in atomic slots, let

$$
\Phi(L)=gL+a\log_2\max\lbrace 1,L\rbrace.
$$

The conservative endpoint of the inverse at $I_\epsilon-\beta$ gives the
continuous cost lower bound. The reporting unit $\mathrm{st}_R$ contains
$g$ bits; it does not remove the overhead or nonlinear inversion. Taking
the ceiling is justified only for a declared integer atomic-slot cost domain.
An unspecified cost domain returns no integer bound.

Logarithms use 64-digit Decimal enclosures and rational endpoints. Square
roots and inversion preserve the lower-bound direction. Serialized interval
endpoints round outward; the short display rounds down. The upper endpoint
of `calculator_enclosure_slots` encloses the calculation and is **not** a
physical upper bound on the optimum cost. Partial inversion results retain a
conservative endpoint and report their numerical status.

See [Numerical and input limits](#numerical-and-input-limits) for accepted
input sizes and certificate budgets.

## Fixed-projector counts

Before collecting data, prepare and preserve an acquisition protocol:

```bash
python -m rcc_refcert bound template protocol > protocol-input.json
python -m rcc_refcert bound prepare-protocol protocol-input.json > frozen-protocol.json
```

The protocol binds the task, witness ID, projector rank $k$, fixed sample size
$N$, and statistical failure budget $\delta$. Preserve its full digest with the dataset. The
calculator supports a predeclared projector, independent and identically
distributed sampling with a fixed sample size, ideal readout and no leakage.
Keep the projector definition and dated acquisition records with the data.
The digest identifies the protocol and the rank sets the uniform-reference
baseline $k/d_R$. When $k=d_R$ the projector covers the entire support.
Under ideal readout every trial then gives a hit. A smaller count is a mismatch
between the data and the protocol.

For $h$ hits in $N$ trials, the one-sided Hoeffding endpoint is

$$
p_L=\max\left\lbrace 0,\frac{h}{N}-\sqrt{\frac{\ln(1/\delta)}{2N}}\right\rbrace.
$$

Its conservative lower endpoint enters
$\max\lbrace 0,\log_2((p_L-\epsilon)d_R/k)\rbrace$ when $p_L>\epsilon$;
otherwise the information lower bound is zero. Coverage at least $1-\delta$
refers to this event under the declared sampling model.

To try the full path, generate the example dataset of 550 hits in 1,000 trials:

```bash
python -m rcc_refcert bound template counts > projector-counts.json
python -m rcc_refcert bound counts projector-counts.json --format json > projector-result.json
python -m rcc_refcert bound replay projector-result.json
```

For your own acquisition, copy `task` from `protocol-input.json` and
`protocol` from `frozen-protocol.json` into the counts request.
Set `data.protocol_id` to the frozen
protocol's `id` and `data.protocol_sha256` to the saved digest. Enter the
fixed sample size, observed hits, dataset ID and origin in `data`. Save this
request and its result under new names to keep the example available for comparison.

### Target and reference counts for the same effect

Apply the same predeclared binary measurement to a target preparation and to the model's reference state. The two observed acceptance rates bound how much structure the preparation must generate. Run the synthetic example with your installed interpreter:

```bash
python -m rcc_refcert bound template effect-counts > effect.json
python -m rcc_refcert bound counts effect.json --bundle effect.rccbundle
python -m rcc_refcert bundle verify effect.rccbundle
```

The example accepts basis state 0 and pools the other three outcomes into `no`. Of 1,000 shots on each preparation, 550 target shots and 250 reference shots give `yes`. One-sided Hoeffding endpoints with failure budget 1/40 per arm give a target response above 0.50705 and a reference response below 0.29295, jointly with at least 95% coverage. At generation tolerance 0.1 the direct route certifies at least 0.47457747 bits. In the eight-output model below this gives at least 0.15819249 atomic slots, or **at least one slot** for integer costs. The hypothesis-testing route at parameter $\eta = 1/2$ (requiring target acceptance at least $1-\eta$) certifies 0.44936061 bits on those same two events. The stronger valid route determines the reported bound.

On the declared ideal support, $\sigma_R=I/d_R$ implies $p_\rho\leq d_R b_U$ for any state $\rho$ with ideal effect acceptance $p_\rho$ and reference upper bound $b_U$. A target lower endpoint above this ceiling signals inconsistent inputs. This check also applies to state-only analyses with a declared support. For a known exact reference response $b$, applying the inequality to the complementary effect gives $p_\rho\geq 1-d_R(1-b)$, which constrains the alternatives used for planning.

To use your own data, freeze the settings before collecting either batch:

```bash
python -m rcc_refcert bound template effect-protocol > effect-protocol.json
# Edit the two state IDs, measurement, exhaustive labels, batch IDs, budgets and shot counts.
python -m rcc_refcert bound prepare-protocol effect-protocol.json > frozen-effect.json
```

Use the normalized `protocol` from `frozen-effect.json` in your request.
Each arm's `arm_sha256` binds its acquisition settings. Keep it and the
`dataset_id` with that batch. Enter both raw bin counts, including any zero,
and set `data.<arm>.origin` to `observed_counts` or `simulation`. The result
records a separate `data_sha256` for the supplied data.

Each sample consists of fixed-size IID trials for the declared state and
measurement. Both state identities must agree with the task. Keep the
physical readout definition, sampling dates and model premises with the study.

- To try different synthetic counts, copy the example request to `effect-low.json`
  and set its target histogram to `{"yes":300,"no":700}`. Run
  `python -m rcc_refcert bound counts effect-low.json --bundle effect-low.rccbundle`.
  At this tolerance the contrast gives a zero lower bound, and the target
  acceptance falls below the hypothesis test's threshold.
- For a **known reference response**, remove `data.reference` and set `protocol.reference` to the following object.

  ```json
  {
    "kind": "exact",
    "state_id": "uniform-C4",
    "response": "1/4",
    "source": "rank-one projector evaluated on I/4"
  }
  ```

  A deterministic upper bound uses `upper_bound` with its supporting source.
  The target batch keeps its acquisition identity. A sampled reference with
  zero hits still contributes its statistical upper endpoint.

  A deterministic zero response on a full-rank uniform reference forces a
  zero effect on that support. With ideal readout, a single target hit then
  gives a support conflict. With a calibrated false-positive rate, observed
  hits can occur even when the ideal effect is zero. The calculation checks
  whether the calibrated target interval admits zero.

- To compute **state-side information alone**, omit `task`. A declared task missing one of RCon, TC or RA retains the information and lists the missing process premise. A smoothing radius can cover several smaller generation tolerances. Changing the task tolerance produces a new derivation from the original sampling events.

In Python, pass the same request to `rcc_refcert.bounds.bound_from_counts`. `prepare_effect_protocol` freezes a declaration, and `hoeffding_lower`, `hoeffding_upper` and `fixed_effect_information` expose the conservative scalar operations. Use `rcc_refcert.workflows.save_effect_bundle(path, request, result)` to share a Python calculation. The installed input schema is `bounds/data/fixed_effect_counts.schema.json`. The JSON result includes the exact endpoints, sampling ledger, each route's eligibility, the model qualifications in the input snapshot and the selected cost bound. [Bundle format and verification](ANALYSIS_BUNDLES.md#fixed-effect-counts)

### Plan a fixed sample size

How many trials give a 90% chance of certifying that the ideal target acceptance exceeds 0.8, if its true value is 0.9? Use a one-sided sampling failure budget of 0.05 in the planning request:

```bash
python -m rcc_refcert bound template sample-plan > plan.json
python -m rcc_refcert bound plan plan.json --counts-request planned-counts.json
```

| Target endpoint method | Minimum fixed trials | Minimum accepted outcomes | Design power |
|---|---:|---:|---:|
| Clopper–Pearson | 112 | 97 | 0.907795 |
| Hoeffding | 253 | 222 | 0.900303 |

Use `protocol.target.method` to choose `clopper_pearson` or `hoeffding` before acquisition. The response goal uses a strict inequality; both endpoints and the hit threshold respect that choice. The design searches every smaller integer sample size. Power can fall when the required hit count rises. Use `fixed_samples` in place of `max_samples` to evaluate an existing budget. An `expected_response` range such as `["0.89","0.91"]` gives the worst power over that interval and the two endpoint powers. If a calibration or support constraint limits the highest compatible hit count, the report also gives that count. Trials beyond the feasible interval do not contribute to power.

For a **preparation-cost goal**, supply your qualified `task`, match the target and reference IDs in the protocol, and set `goal` to e.g. `{"cost_above_slots":"0"}`. The planner uses the same smoothing radius, reference upper response and cost inversion as the counts report. A known ideal reference response or upper bound needs its source. For a sampled reference, use its original frozen arm and attach its bound raw batch as `reference_data`. The target sample is then a new, fixed-size IID acquisition conditional on the prior reference data. The output retains that reference event and its share of the joint failure budget.

For example, plan a measurement that rules out a zero-slot preparation in
the fixed eight-output model. For `mixed-cycle-0` the assumed target response
is $11/20$ and the rank-one event has reference probability $1/4$ on $I/4$.
The design calls for at least 90% power.

```python
import json
from rcc_refcert import plan_counts
from rcc_refcert.bounds import load_template

design = load_template("sample-plan")
design["task"] = load_template("counts")["task"]
design["protocol"]["target"]["state_id"] = design["task"]["target"]["id"]
design["goal"] = {"cost_above_slots": "0"}
design["expected_response"] = "11/20"
plan = plan_counts(design)
print(plan["samples"], plan["minimum_hits"])  # 53 trials, at least 25 hits
with open("cost-counts.json", "x", encoding="utf-8") as output:
    json.dump(plan["counts_request"], output, indent=2)
```

At $11/20$, the probability of reaching 25 hits in 53 trials is 90.012%.
With only eight trials the threshold would be six hits and the power just
22.013%. The one-sided confidence procedure gives at least 95% coverage
under the declared protocol. With 25 or more hits in the planned 53 trials,
the resulting lower bound is at least one atomic slot.

In the command-line `max_samples` search above, the planner writes `planned-counts.json` when it
finds a design with the requested power. Choose an unused output name. If the
search reaches its limit first, the report gives the largest sample size
checked and leaves the counts request empty. You can increase the limit or
revise the goal before acquisition.

With a prespecified `fixed_samples` budget, a result marked
`fixed_n_below_power` includes a fillable request for that budget and reports
the power it actually achieves.

After collecting the planned target batch, enter both counts and their
origin in `cost-counts.json` for the cost example. For a second acquisition, choose new request
and bundle names. The design power refers to the assumed response. The
following commands calculate and verify the certificate for the observed counts:

```bash
python -m rcc_refcert bound counts cost-counts.json --bundle cost-study.rccbundle
python -m rcc_refcert bundle verify cost-study.rccbundle
```

For an immediate **25-shot example**, generate a completed synthetic request with `bound template binomial-counts` and analyze it with `bound counts`. With 14 acceptances, known reference 1/4 and radius 0.1, the one-sided 95% Clopper–Pearson lower endpoint exceeds 0.3786. This certifies one integer slot in the eight-output model. The same observations under a prespecified Hoeffding analysis give zero slots. Choose the endpoint method during design. Both methods bind to their own frozen acquisition identities.

### Calibrate a known binary readout

For ideal acceptance probability $p$, a known false-positive rate $f$ and false-negative rate $h$ give observed acceptance $y=f+(1-f-h)p$. Before freezing the protocol, set `effect.calibration` in the shared measurement description to the following object.

```json
{
  "kind": "known_binary",
  "false_positive": "1/10",
  "false_negative": "1/5",
  "source": "Exact readout channel specified for this simulation."
}
```

Raw counts describe the observed readout. Each arm's response refers to the ideal binary effect. A sampled arm uses the one-sided observed interval appropriate to its role and the sign of the slope. The calculator intersects its inverse image with $[0,1]$. A constant readout can leave the full interval feasible. An empty intersection gives a readout conflict and no process cost. A deterministic reference response already refers to the ideal effect. With a negative slope ($1-f-h \lt 0$), the planning report counts the observed **reject** label as favorable evidence. The record retains the observed endpoint, its direction, and the inferred ideal interval. When the binary readout matrix itself is estimated from finite calibration probes rather than known exactly, use the [finite-sample binary calibration workflow](REPLAY_RESEARCH_INPUTS.md#propagate-finite-binary-readout-calibration) (`bound template calibrated`, `finite_binary_cp_v1`).

**Arithmetic and scale.** Clopper–Pearson encloses each endpoint on a grid
of spacing $2^{-48}$ using integer binomial-tail comparisons. Each sampled
arm can contain up to 4,096 observations. The report rounds lower endpoints
down and upper endpoints up. The JSON record preserves the exact endpoints.

Power planning supports up to 1,024 target trials with observed design
probabilities of at most 128 denominator bits. Exact comparisons determine
whether a design reaches the requested power. Text and JSON give conservative
rounded power values.

**Python and file outputs.** The `rcc_refcert.bounds` module exports
`plan_counts`, `clopper_pearson_lower`, `clopper_pearson_upper` and
`binary_readout_preimage`. The top-level package also exports `plan_counts`,
`prepare_effect_protocol` and `with_reference_certificate`. Use exact
fractions or decimal strings for portable JSON inputs.

Use `bound counts --bundle` to archive a fixed-effect calculation and
`--output` to save a text or JSON report. Existing paths require
`--overwrite`. Exit status 1 indicates a file-delivery problem. If a plan
produces no counts request and the named file already exists, the message
identifies it as an earlier run's file. Status 2 indicates invalid,
unsupported or budget-limited input. [Paper-to-code map](PAPER_MAP.md#terminal-state-calculation-interfaces)

## Fixed eight-output model

`rcc_refcert.bounds.terminal_model.build_terminal_model()` constructs one
four-dimensional model. Its eight distinct terminal reset channels produce
four basis pure states and four cyclic permutations of
$(11/20,3/10,1/10,1/20)$. Each Kraus family has entries
$K_{ij}=\sqrt{p_i}\lvert i\rangle\langle j\rvert$, so the physical channel is
trace preserving and resets every normalized input to the named diagonal state.
The eight length-three codewords exhaust its complete program domain. Their
Kraft sum is one, and their equal-weight output sum is exactly $I/4$.

Each admissible process is a single terminal action costing one atomic slot; no
zero-action program terminates. Exact transcription therefore uses $a=0$ and
$\gamma=0$ with bandwidth $g=3$ bits per slot. Reference domination has
$C_U=1$ by the exact equal-weight sum. Distinctness follows from the different
reset outputs. These conditions qualify the declared eight-program domain.

The mixed target at tolerance $0.1$ has a continuous lower bound of about
$0.282666$ slots and integer bound one. At this tolerance, the spectral cap is
$0.45$. The information bound reaches zero at the saturation radius $0.35$.
A pure target at zero tolerance has continuous bound $2/3$ and integer
bound one. Each of the eight named targets has an explicit one-slot preparation.

<a id="connect-an-h3-or-h4-proof-object"></a>

## Use a reference certificate in a bound calculation

`with_reference_certificate(task, model, certificate, source=...)` checks a
Bellman–Choi certificate (H.3) or reference-potential certificate (H.4) against
the supplied finite-control model. These are represented by
`BellmanChoiCertificate` and `ReferencePotentialCertificate`, respectively.
The task model ID must match the model name,
the dimensions must match, and the reference matrix must be the nominal uniform
state. The returned task records hashes of the actual binary model and proof
object, the numerical evidence level, tolerance, method and source.

The fixed eight-output model supplies a small runnable example. Build a
Bellman–Choi candidate from its linear value map, then let the adapter verify
it and bind the resulting upper constant to a new spectrum task:

```python
from rcc_refcert import BellmanChoiCertificate, linear_value_choi_envelopes
from rcc_refcert.bounds import (
    bound_from_spectrum,
    load_template,
    replay_record,
    with_reference_certificate,
)
from rcc_refcert.bounds.terminal_model import build_terminal_model

model = build_terminal_model()
certificate = BellmanChoiCertificate(linear_value_choi_envelopes(model), 1.0)
certified_request = load_template("spectrum")
analytic_result = bound_from_spectrum(certified_request)
certified_request["task"] = with_reference_certificate(
    certified_request["task"],
    model,
    certificate,
    source="H.3 value-map candidate for the fixed eight-output model",
)
reference = certified_request["task"]["model"]["reference_domination"]
certified_result = bound_from_spectrum(certified_request)
print("Reference evidence:", reference["evidence"]["level"])
print("Propagated C upper bound:", reference["upper_constant"])
print("Analytic-model lower bound:", analytic_result["cost"]["lower_bound_slots"])
print("Certificate-based lower bound:", certified_result["cost"]["lower_bound_slots"])
print("Integer lower bound:", certified_result["cost"]["integer_lower_bound_slots"])
print("Scalar replay matches:", replay_record(certified_result)["matches"])
```

The template's analytic declaration uses $C_U=1$. The adapter includes the
matrix verifier's correction budget in its upper constant, so the continuous
lower bound is slightly smaller: about $0.28266563547$ slots instead of
$0.28266563552$. Both calculations give integer lower bound one, and the
certificate evidence remains `numerical`. An H.4 reference-potential candidate
uses the same adapter entry point.

New bindings identify their `input_hash_format` as
`rcc-refcert.matrix-bytes.v1`. Arrays are hashed in bounded C-order chunks,
with shape, numeric dtype and little-endian representation recorded in the
snapshot. Equivalent memory layouts and byte orders give the same digest;
shape, dtype and entry changes remain distinguishable. Supported array types
are NumPy booleans, integers through 64 bits, floats through 64 bits and
complex numbers through 128 bits. Earlier declarations without a format field
remain readable; their hashes describe the earlier value-list snapshots.
For standalone records, `bound replay` can reproduce calculations from
supported earlier public releases. Only the producer version stamp may
differ. A schema-1 certificate bundle checks `same_version_replay` separately
and requires the original producer version for that check.

Only a passing report's propagated `constant` is used. Its exact binary value
is preserved as a rational number, with the nonnegative-overhead convention
$\max(1,C)$. A candidate constant, an inconclusive report or an H.34 point
estimate cannot enter through this adapter. Scalar enclosure does not upgrade
the matrix verifier into a rigorous interval-matrix backend, and the adapter
leaves the external RCon, TC and RA declarations intact.

Use the returned task before freezing a measurement protocol. Saved evidence
hashes in a bound record identify the proof inputs; the record does not contain
the original matrices. An [analysis bundle](ANALYSIS_BUNDLES.md) preserves the
complete model, proof object, numerical controls, bound requests, and historical
results for independent revalidation. The
[cyclic-register example](CUSTOM_MODELS.md#cyclic-noisy-reset-register) shows
this workflow for both exact spectra and synthetic counts.

The bundle verifier compares the fresh conservative constant with the saved
one. A passing matrix result with a larger constant produces a fresh bound and
does not by itself support the historical bound. For counts, any changed bound
is reported as a separate derivation from the original acquisition event;
the protocol and dataset remain unchanged.

## Numerical and input limits

The input budgets include 4096 eigenvalues, a 65536-bit aggregate denominator
estimate before spectrum arithmetic, 8192-bit rational inputs, bounded exact
decimal exponents, 32 levels of JSON nesting, and a 2 MB CLI limit for scalar
inputs. Expanded task-count requests use the [separate task and archive
budgets](#replaying-high-cardinality-task-counts).
The general count limit is $10^{12}$ samples. Exact Clopper–Pearson
endpoints support up to 4,096 observations per sampled arm.
Scalar strings allow 512 characters for decimal notation and 5000
for integer or fraction notation; all forms share the rational bit budget.
User decimals have an absolute exponent limit of 2048. Serialized result
decimals have a separate 512-character and absolute exponent limit of 8192,
allowing outward-rounded endpoints to represent accepted exact inputs.
Inputs and records beyond their respective budgets fail explicitly.

Before reference allocation, hashing or verification, the H.3/H.4 adapter
checks an output-dimension limit of 1024 and a matrix-element estimate. The
estimate sums numeric input entries, one family of Choi blocks (H.3) or control
matrices (H.4), the output matrix, and the block-level correction system.
Its default limit is 1048576 elements; pass `limits=ComputationLimits(...)`
from `rcc_refcert` to adjust `max_matrix_elements`. This is an algorithm
preflight estimate, not a peak-memory or execution-time bound. Direct H.3/H.4
verification, task binding, and bundle verification share the certificate
matrix preflight. The 1024 output-dimension cap is specific to task binding.

## Records, zero results and replay

The spectrum and fixed-projector routes use `rcc-refcert.bound-record`, version 2.
Target/reference effect counts use `rcc-refcert.fixed-effect-record`, version 1.
Task-level reset, paired, stratified, and finite-calibrated counts use `rcc-refcert.task-observation-result`, versions 1–4. Each scalar record includes the
model, qualification, path, parameters, calibration, reference treatment,
flags, exact input snapshot, hash and producer version. The installed JSON
Schema checks shape; `validate_record` checks cross-field consistency;
`replay_record` recomputes the entire scalar record. For supported public producer releases, it permits only the producer version stamp to differ and names both versions in the cross-release receipt.

A completed zero result exits successfully and explains whether smoothing,
sampling margin, reference contrast or model overhead exhausted the bound.
CLI completion exits 0, and file-delivery errors exit 1. For scalar bounds
(spectrum, fixed-projector, and fixed-effect routes), invalid input,
unsupported contracts, exhausted budgets, partial numerical results, and replay
mismatches exit 2. For recognized task-count requests and task plans,
`bound counts` can exit 0 with `analysis_state` set to `partial` (check
`analysis_state` and `evidence_layer` in the JSON), while exhausted budgets and
delivery errors exit 1 ([output contract](OUTPUT_CONTRACT.md#terminal-state-bound-records)).
The `reproduce` command continues to use exit 1 for reference mismatches.

### One paid reset from independent task histograms

The following example compares a target and a reference on a fixed-width
register, starting from the uniform state, with unital free operations and
one paid single-qubit pure reset. The output is unconditional, with no free
pure auxiliary qubits. In this model the reference response can increase by
at most a factor of two. Supply a joint histogram per task and specify the
event in terms of named bits.

```python
from rcc_refcert import bound_from_counts
from rcc_refcert.workflows import from_task_counts

layout = {"registers": [{"name": "c", "bits_lsb_first": ["a"]}], "axes": ["a"]}
event = {"axes": ["a"], "accepted": ["1"]}
observations = from_task_counts(
    {"T1": {"1": 3, "0": 1}, "T2": {"1": 1, "0": 1}},
    {"R1": {"0": 3}},
    bit_mapping=layout,
    event=event,
)
request = {
    "schema": "rcc-refcert.task-observation-request",
    "schema_version": 1,
    "observations": observations,
    "budget": {
        "model": "builtin:paid_pure_reset_v1",
        "max_resets": 1,
        "width": 1,
        "target_id": "worked example",
        "epsilon": "1/20",
    },
    "sampling": {
        "method": "task_geometric_v1",
        "independent_fixed_tasks": True,
        "target_risk": "1/6",
        "reference_risk": "1/8",
    },
}
result = bound_from_counts(request)
```

This exploratory example returns a target mean of 5/8, giving the two tasks
equal weight. For the same calculation on a long CSV with columns
`task_id,arm,bitstring,count`, use `read_task_counts_csv(path, bit_mapping=layout,
event=event)` from `rcc_refcert.workflows`. A request saved as JSON can be run
with `rcc-refcert bound counts request.json --details`.

For a preselected event measured with the original bit mapping, set
`sampling.event_selection_mode` to `prespecified` and `sampling.analysis_role`
to `acquired_protocol`. Identify the contemporaneous plan in
`sampling.selection_source`. If the tasks in each arm are independent, the
geometric endpoints bound each arm's mean expected event frequency even when
shots within a task are dependent. Each arm uses its own tail risk. For coverage on this acquisition, also set `sampling.analysis_timing` to
`prospective` or supply `sampling.frozen_method_source` documenting when the
method and risks were fixed. A retrospective application leaves that coverage unassigned. For one
paid reset the margin is the target lower endpoint minus the trace-distance
tolerance and twice the reference upper endpoint. JSON gives the exact fraction.

On the one-qubit register used here, a single pure reset followed by free
unital operations suffices to prepare any target state. These counts illustrate
task weighting. To test a budget below the full register width, run the
[two-qubit example](REPLAY_RESEARCH_INPUTS.md#test-a-reset-budget-and-reuse-its-definitions).
Its guide explains the target, reference and measurement evidence needed to
interpret a positive statistical margin as a lower bound on preparation cost.

### Replaying high-cardinality task counts

The sparse task-count reader accepts up to **1,024 measured bits**.
The width counts positions in one joint outcome. The shot count tells you
how often the device returned an outcome. The [power planner](#plan-a-fixed-sample-size)
has a separate limit on the number of trials in a design.

A schema-6 task bundle retains each task's complete histogram, bit order,
denominator and event hits. The archived `request.json` can be passed directly
to `rcc-refcert bound counts`. The tested synthetic case has 704 independent
task histograms with 1,024 distinct 104-bit strings each (720,896 observations).
The task request is limited to 128 MiB and 2,000,000 JSON nodes, counting both
keys and values. The complete uncompressed archive is limited to 128 MiB and
the stored ZIP to 64 MiB. The manifest and result count toward the total.
Scalar calculation inputs retain the 2 MB limit.
