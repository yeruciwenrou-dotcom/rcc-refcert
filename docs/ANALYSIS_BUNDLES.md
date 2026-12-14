# Share and reverify an analysis

An analysis bundle contains the inputs needed to recompute a result and the
author's saved evidence for comparison. A recipient can independently check
the calculation without the author's modeling script.

| Calculation | Bundle contents | Reader version |
|---|---|---|
| Model certificates and terminal-state bounds | Model and proof arrays, numerical controls, requests and historical results; container schema 1 | 0.2.0 or later |
| Preparation costs and subsystem complexity profiles | Requests, models, candidates, windows and historical results (container schema 2) | 0.3.0 or later for the original workflow fields. Requests that set `on_gain_failure` require 0.4.0 or later. |
| Fixed-effect target and reference counts | Raw histograms, frozen measurement and sampling plans, model premises and historical result (container schema 3) | 0.4.0 or later |
| Complete projective readouts | Frozen acquisitions, histogram counts, windows and result (container schema 4) | 0.4.0 or later |
| Cluster and cooling studies | Raw acquisitions, register layout, constraints, model and study result (container schema 5) | 0.4.0 or later |
| [State series and task-level counts](REPLAY_RESEARCH_INPUTS.md) | Encoded states and reference, or per-task histograms and event definitions, with the request and saved results (container schema 6) | 0.5.0 or later (0.5.0rc12 for the current release candidate) |

**Starting the next batch.** Use `rcc-refcert bundle scaffold-next first.rccbundle --out next`
with a schema-6 task-count bundle.
The command verifies the saved calculation before exporting its reusable
definitions. In the [reset example](AGENT_GUIDE.md#reuse-a-model-in-a-new-acquisition)
it carries the model, reference and event into a blank request. Supply the
new target, tolerance, mapping, sampling design and evidence for that batch.
For a state series or window analysis, start from the relevant state or probe
request and use `bundle verify` to reproduce the original result.

Use a bundle when handing results to a collaborator, preserving a calculation
for review, or comparing numerical environments. The existing bound record
remains useful for exact scalar replay; it contains input hashes rather than
the complete model and proof arrays.

## Reverify a bundle you received

Use the producer version supplied with the `.rccbundle` file, or a compatible
reader from the table above. Install it from
the [wheel](../README.md#install) or the
[source quickstart](../README.md#install-from-source). Replace `received.rccbundle`
with your file's path:

```bash
python -m rcc_refcert bundle inspect received.rccbundle
python -m rcc_refcert bundle verify received.rccbundle --output received-verification.json
```

Use the interpreter from your active installation. Verification itself needs
only the installed package and bundle. To run a script under `examples/`,
use the [source quickstart](../README.md#install-from-source) from the checkout root. The [installation instructions](../README.md#install) include Windows shell and encoding details.

`inspect` checks stored data, object bindings and result consistency. `verify`
recomputes the analysis and compares fresh evidence with the saved history.
The bundle stays unchanged; `--output` writes a separate recipient report.

Workflow readers check numerical decisions against the saved candidate errors,
legal programs and numerical diagnostics before reporting a consistent record.
The recipient's resource limits apply before reconstructing matrices. Compound
workflow records have bounded storage for both original and effective inputs;
the [workflow guide](COST_AND_WINDOWS.md#reports-limits-and-revalidation) gives
their capacity and delivery rules.

For cost and window results, continue to
[complete cost and window workflows](#complete-cost-and-window-workflows).
The certificate examples and detailed contracts below concern schema 1.
For the cyclic-reset certificate example, a successful verification includes:

```text
Stored record consistency: pass
Fresh matrix verification: pass (numerical)
Fresh certificate constant: 1.0000000001000002
Historical certificate constant: 1.0000000001000002
Historical results supported: yes
```

The two request sections each report `scalar comparison match`,
`Same-version replay: match`, and `Integer lower bound: 2`. The decimal
constants may differ across numerical environments.

`inspect` checks the stored record and identifies its producer. `verify`
then checks the matrices afresh. Read **Fresh matrix verification** and
**Historical results supported** together: the first concerns the current
certificate check; the second asks whether that result supports the earlier
calculation. A different producer version can leave exact scalar replay
unavailable while fresh matrix verification remains possible.

Verification can also run from another directory: use the full path to the
installed environment's Python and to the bundle. Choose an unused report
filename. The original bundle remains unchanged, and `--output` saves the
full comparison report as JSON.

### Use the verified data in a new calculation

For schema 1, compare `historical_verification` with `fresh_verification`.
For a schema 2–6 bundle, verification writes the freshly calculated record
under `fresh_result`. The archive also contains the ordinary request used by
the command-line tools. From the directory containing the two files above,
run the following Python once for each new output directory:

```python
import json
from pathlib import Path
from zipfile import ZipFile

out = Path("received-analysis")
out.mkdir()
verification = json.loads(Path("received-verification.json").read_bytes())
with ZipFile("received.rccbundle") as archive:
    version = json.loads(archive.read("manifest.json"))["schema_version"]
    request = json.loads(archive.read("request.json"))
if version == 2:
    request = request["original"]
(out / "request.json").write_text(
    json.dumps(request, indent=2) + "\n", encoding="utf-8"
)
(out / "fresh.json").write_text(
    json.dumps(verification["fresh_result"], indent=2) + "\n", encoding="utf-8"
)
```

For a cost task, save the `effective_request` object from
`received-analysis/fresh.json` as `other-task.json`. It contains the full
candidate programs even when the original request used `preset_defaults`.
Edit the candidates, keeping the model, full target and tolerance fixed.
Save the second result as JSON for the comparison below.

```bash
python -m rcc_refcert cost analyze other-task.json --format json --output other-cost.json
```

Choose the command for your calculation. For a study, set the new search
budget above the one reported by the first run. Plotting uses the `plots` extra.

| Calculation received | Continue from the verified data |
|---|---|
| Schema 2, candidate costs | `python -m rcc_refcert cost compare received-analysis/fresh.json other-cost.json` |
| Schema 2, state windows or schema 4, projective counts | `python -m rcc_refcert window analyze received-analysis/request.json --csv received-analysis/windows.csv --plot received-analysis/windows.svg` |
| Schema 3, fixed-effect counts | `python -m rcc_refcert bound counts received-analysis/request.json --bundle received-analysis/counts.rccbundle` |
| Schema 5, cooling study | `python -m rcc_refcert study analyze received-analysis/request.json --max-dp-updates 2000000 --bundle received-analysis/extended.rccbundle` |
| Schema 6, state series | `python -m rcc_refcert window analyze received-analysis/request.json --csv received-analysis/series.csv --plot received-analysis/series.svg` |
| Schema 6, task counts | `python -m rcc_refcert bundle scaffold-next received.rccbundle --out next-batch` (for a fresh batch) or edit `received-analysis/request.json` and run `bound counts` |

Schema 1 carries model and proof arrays. Use the matrix-verification workflow
below for those files.

## Export and check

To create a bundle of your own, use the same quickstart environment and run
the complete example from the checkout:

```bash
.venv/bin/python examples/cyclic_reset_workflow.py --bundle cyclic-reset.rccbundle
.venv/bin/python -m rcc_refcert bundle verify cyclic-reset.rccbundle \
  --output cyclic-reset-verification.json
```

Use a new filename for each exported bundle and verification report. The
verification command preserves the original bundle and writes fresh evidence
separately. Send the bundle and its producer version to the recipient; pin the
same package version for exact historical scalar replay. The
[recipient workflow](#reverify-a-bundle-you-received) needs no example scripts.

For a Python workflow, `save_analysis_bundle(path, model, certificate,
requests=[...], tol=..., source=...)` saves one proof object and zero or more
bound requests. Each request has a `kind` of `spectrum` or `counts` and a
`request` containing the ordinary bound API input. Bind every task with
`with_reference_certificate` before creating the bundle. Freeze counts
protocols only after that task has been fixed.

For a certificate-only analysis, pass `requests=[]`. The bundle still contains
the full model, candidate, and numerical verification. This is useful when the
research question concerns reference domination without a terminal-state
target.

`verify_analysis_bundle(path, tol=None, limits=...)` exposes the same fresh
verification through Python. Omitting `tol` uses the recorded tolerance. An
explicit tolerance produces a new report; it never changes the saved controls
or historical result.

## Record the software revision

Run `rcc-refcert --version` in the calculation environment and keep the
output alongside the bundle. A wheel or source distribution supplies its
build commit even when `RCC_REFCERT_SOURCE_REVISION` is unset or points to
another checkout.

For an unstamped checkout, first check that `git status --short` is empty
and that the installed code comes from this checkout. Record the commit and set the revision
in the shell that will run the calculation.

```bash
git rev-parse HEAD
export RCC_REFCERT_SOURCE_REVISION="$(git rev-parse HEAD)"
rcc-refcert --version
```

In PowerShell, use `$env:RCC_REFCERT_SOURCE_REVISION = git rev-parse HEAD`.
For an unstamped checkout, `--version` prints the package version only.
Keep the commit printed by `git rev-parse HEAD` with that output.
RefCert checks that the value is a 40-character Git ID. The person running
the calculation must check that it identifies the source in use.

| Bundle schema | Where to find the commit |
|---|---|
| 1 and 2 | `bundle inspect` identifies the original producer. The fresh verification report gives the verifier's `producer.source_revision`. |
| 3–5 | The producer records the package name and version. Supply the commit separately. |
| 6 | Both inspection and verification preserve the original `producer.source_revision`. Keep the verifier's `--version` output with the fresh report. |

Where present, `source_revision` is `null` if neither source supplies a commit.

<a id="three-questions-three-answers"></a>

## How to read the verification report

The verification report separates these questions:

| Question | Evidence |
|---|---|
| Are the stored inputs and results internally consistent? | Format, component digests, model/proof binding, and request/history checks |
| Does the old scalar calculation replay? | Same-producer-version replay from the original exact request |
| Does current numerical verification support the historical constant? | Fresh matrix verification and comparison with the saved constant |

These checks have different meanings. A digest establishes input identity. A
scalar replay recomputes the recorded arithmetic. Fresh certificate
verification checks the supplied matrices and error budget in the current
environment. The external model qualifications and sampling premises remain
visible alongside these results.

## Compare historical and fresh constants

Floating-point results can vary across environments. Historical support is
assessed using the unrounded conservative constants.

- If the fresh verification passes and its usable constant is no larger than
  the saved constant, the fresh numerical evidence supports the historical
  constant for the same input and declarations.
- If the fresh usable constant is larger, the fresh result supplies a new
  conservative bound and historical support is recorded as `no`.
- A failed or inconclusive verifier, or a resource refusal, is reported with
  the corresponding diagnostics.

For example, verifying the cyclic-reset bundle with the explicit tolerance
`1e-8` gives a fresh constant approximately `1.0000000100000002`, larger than
the historical `1.0000000001000002`. The matrix check passes, historical
support is `no`, and the integer bound remains **two**. The report gives the two
unrounded constants alongside the integer bounds. The command and its
separate output file appear [below](#format-and-numerical-identity).

For terminal-state tasks, comparison uses the same $C\ge1$ convention as the
certificate-binding adapter. A finite certificate may report a smaller
constant, but the bound task normalizes its usable constant to at least one.
The original candidate, report, and task remain in the bundle.

The schema-1 `same_version_replay` check needs the original producer version.
A different version can still verify the full model and proof afresh.
For a standalone scalar record, [`bound replay`](TERMINAL_BOUNDS.md) accepts
supported earlier public releases when only the producer version stamp differs.

The `bundle verify` command uses these exit codes:

| Exit code | Result |
|---|---|
| `0` | Fresh verification passes and the historical results are supported |
| `1` | Fresh verification did not pass, or support for the historical results is unresolved or negative |
| `2` | Invalid input or an output-file error |
| `3` | The requested work exceeds the computation budget |

Exit `1` still produces a comparison report. Check the fresh verification
outcome and the evidence for the historical results. For schema 1, read
the matrix verification and scalar comparisons separately. `bundle inspect`
checks the stored record for consistency and exits `0` when that check succeeds.

For exit `2`, read the input or output-path diagnostic; if the destination
already exists, keep it and choose a fresh filename. For exit `3`, review the
reported budget and the model size before explicitly changing the limit.

## Preserve the original counts event

A counts request binds a declared target, projector, fixed sample size,
statistical failure budget, and dataset to its original protocol. Revalidation
uses the original request and protocol digest.

When a new numerical certificate constant changes the bound, the verifier
reports a separate derived result linked to the original acquisition event.
The same supported probability statement is used for deterministic
post-processing with the fresh constant. The saved record identifies the acquisition
protocol used for both calculations.

The examples use synthetic counts. For experimental data, retain the
projector definition and dated acquisition and calibration records alongside
the bundle. They document the witness, the fixed sample size and sampling
assumptions, and the readout and support conditions. The embedded protocol
carries the witness ID and rank.

## Format and numerical identity

The `rcc-refcert.analysis-bundle` format has its own schema version, independent
of the bound-record schema. A bundle is a ZIP container with a JSON manifest
and numerical array payloads. It carries data rather than executable Python.
The loader reconstructs the supported finite model, Bellman–Choi certificates
(H.3), and reference-potential certificates (H.4).

Stored-history checks also compare the reported outcome with its individual
checks. A saved `pass` requires passing checks, finite nonnegative binary64
constants, and a reserved error consistent with the rounded subtraction of
the candidate from the usable constant. An H.3 candidate must match its stored
proof object. H.4's coefficient calculation is repeated by fresh verification.
See the [output contract](OUTPUT_CONTRACT.md#complete-analysis-bundles) for
the precise scope. Contradictory history is invalid input, even when container
digests match; both commands reject it before fresh matrix verification.
Consistent failed and inconclusive certificate-only analyses remain readable.

Array metadata retains shape, supported numeric dtype, and logical C-order
entries using a canonical little-endian representation. This preserves the
binary numerical inputs used by the existing certificate hashes. It does not
turn floating-point matrices into exact symbolic channels. Exact scalar
requests retain their rational values separately.

Import checks include container and element budgets, allowed members and
paths, array sizes and digests, model/proof type, and schema version. Unsupported
or incomplete data are rejected. Stored summaries cannot substitute for
missing matrix inputs.

The shared computation budget applies before certificate verification. A
different budget can be chosen explicitly:

```bash
python -m rcc_refcert bundle verify cyclic-reset.rccbundle --max-matrix-elements 2097152
```

Raising the budget permits more work; it does not alter scientific validity or
improve numerical conditioning. A tolerance change is a separate choice:

```bash
python -m rcc_refcert bundle verify cyclic-reset.rccbundle \
  --tolerance 1e-8 --output cyclic-reset-tol-1e-8.json
```

For this example, the larger tolerance yields a larger conservative constant.
The command can therefore exit `1` with a valid fresh verification and a saved
comparison report: the new evidence does not support the smaller historical
constant, even though the fresh integer lower bound remains two.

Keep the original bundle and fresh report together when sharing that
comparison. The [custom-model guide](CUSTOM_MODELS.md) explains the two example
models, candidate preparation, and unresolved numerical states.

## Complete cost and window workflows

With the installed package, save a complete cost task and verify it:

```bash
python -m rcc_refcert cost template cyclic-reset > task.json
python -m rcc_refcert cost analyze task.json --bundle task.rccbundle
python -m rcc_refcert bundle inspect task.rccbundle
python -m rcc_refcert bundle verify task.rccbundle --output task-verification.json
```

Use the same `--bundle` option with `window analyze` for state-window inputs.
These schema-2 archives save the full effective request, including the model,
target basis and tensor labels, candidate words, reference scale, numerical
policy and computation controls. Verification reconstructs the request,
checks its evidence, executes candidates and recalculates windows.

In a preset cost bundle, `request["effective"]` holds the expanded candidate
programs and model. The original request preserves the preset invocation.
To extend the study, copy the verified effective request, edit the copy and
save the new calculation under a new filename.

For an archived request with a fractional action-class count or a fraction
with repeated signs, use the original reader to reproduce the calculation.
When adapting the task, take fraction values from the effective request
and specify an integer number of action classes.

Read `fresh_verification` and `historical_results_supported` in the recipient
report. Exact rational values are compared exactly. Most schema-2 numerical
comparisons use relative and absolute tolerances of `1e-10`. For diagonal
states, window verification compares entropy deficits, mutual information
and their scaled values with relative tolerance only. A positive reading
therefore differs from zero even below `1e-10`. Same-version bitwise replay
is reported separately. For a tolerance scan, each point's request digest
includes that run's resource limits. The reader checks the author's digest,
then compares the cost, gain bound and candidate evidence at each tolerance.
Lower recipient limits can still reproduce every scientific result.

**Replaying older window analyses.** RefCert 0.3 and 0.4 computed mutual
information by subtracting entropies. For very weak correlations, that
subtraction can round a small positive value to zero. When a window record
lacks `diagonal_calculator_revision`, RefCert 0.5 assumes revision 10 for
historical replay. The original algorithm can differ from that assumption.

In this case, `bundle verify` can finish the new calculation
(`fresh_verification.outcome` is `pass`) but report
`historical_results_supported: false` and exit with code `1`. Compare
`historical_result` with `fresh_result` before drawing conclusions about
the discrepancy. To reproduce the original arithmetic, run the version
that created the bundle. For a prerelease, use the source commit recorded
in `producer.source_revision` when available.

Roundoff-derived states can differ in their last bits across numerical
backends. Each saved state must match its own content digest, tensor layout
and numerical policy. Its correction must satisfy the declared density checks
and repair budget; the saved and fresh corrections are compared in trace norm
within the smaller of that budget and the state tolerance. Original input
identities remain exact. This permits supported scientific results alongside
a same-version bitwise replay mismatch.

When a correction exceeds its budget, no derived state is saved. Its reported
magnitude must be finite, nonnegative and greater than that budget. A fresh
attempt is compared at the declared numerical tolerance; the record remains
inconclusive and produces no cost interval or window value.

Verification uses the saved numerical policy. To study a different policy,
edit the request and run a new analysis. The original author result and the
recipient's fresh result retain separate identities.
See the [workflow guide](COST_AND_WINDOWS.md#reports-limits-and-revalidation)
for analysis budgets, presentation options and examples.


### Fixed-effect counts

`bound counts request.json --bundle study.rccbundle` saves the original request and result. A recipient can run `bundle inspect study.rccbundle` to check archive integrity, data bindings, coverage identities and the conclusions implied by the stored endpoints. Run `bundle verify study.rccbundle` to compute the endpoints anew from the raw counts, apply the RCC routes and compare with the saved result. Its JSON report includes both records, historical support and a separate same-version replay comparison. A successful replay can reproduce a zero bound, information-only result or support conflict. The decision field states which conclusion the data support. [Worked example and acquisition format](TERMINAL_BOUNDS.md#target-and-reference-counts-for-the-same-effect)

### Complete projective readouts

Schema 4 saves the full window request, evidence and result. Use
`window analyze request.json --bundle result.rccbundle` to export it.
`bundle inspect` checks member integrity, the request identity and each
protocol and data digest. `bundle verify` rebuilds the confidence ledger,
clipped distributions, window bounds, retention and eligible costs from the
archived counts. It compares the fresh conclusions to the author's record
and reports same-version replay separately. The recipient needs only the
bundle and a version that supports schema 4. The physical measurement and
source declarations remain identified in the request.

### Finite-data research studies

For a cooling study, a recipient can have enough resources to verify the
archived cost interval before every candidate program has been replayed.
When the recipient's budget shortens that list, `candidate_replay` reports
the checked and expected counts and whether the fresh bounds establish the
historical interval. An overlapping but wider fresh interval leaves that
question unresolved. Full-record replay remains inconclusive until every
candidate has been checked. A contradiction in the checked evidence is
reported as a mismatch.

Schema 5 preserves the original count strings or ordered shots, register layout, acquisition protocols, model and result. Use `study analyze input.json --bundle study.rccbundle` and `bundle verify study.rccbundle` to recalculate the graph witness or cooling analysis. Inspection checks the data bindings. Verification repeats the decoding, confidence accounting, inference and model calculations. The report shows the original calculation alongside the fresh result. For example, a newly verified shorter cooling program can tighten the fresh upper bound while the original interval remains valid. See the [research studies](FINITE_DATA_STUDIES.md).

### Research requests and supplied reference states

In schema 6, `calculator_revision` identifies the recorded calculation and
`current_calculator_revision` the calculation used for `fresh_result`.
Task revision 8 checks a single shared calibration against the all-state bound.
Reference revision 9 resolves diagonal density defects and computes integer
partition information by comparing the joint weights with the product of their
marginals. Reference revision 10 uses the same comparison for the uniform
deficit and partition information of exactly diagonal density matrices.
Revision 11 scales the weighted terms before rounding, including cases where
a positive reference probability or likelihood ratio would round to zero.
Window results record this choice in `diagonal_calculator_revision`.
For records without this field, see the [window replay limits](#complete-cost-and-window-workflows).
For explicitly versioned calculations, `historical_results_supported` describes
reproduction under the recorded calculation. Check `current_result_matches_archive`
separately and use `fresh_result` for current decisions.

A new model qualification can change the fresh decision on the same counts. For binary64 reference spectra, relative entropy ($D$) and unsmoothed max-relative entropy ($D_{\max}$) have separate local precision tests. Near a precision threshold, the verification report (`precision_transitions`) can identify a change in $D_{\max}$ and show that $D$ was reproduced while the overall comparison remains a mismatch. The [research input guide](REPLAY_RESEARCH_INPUTS.md) gives the numerical policy and worked examples.
