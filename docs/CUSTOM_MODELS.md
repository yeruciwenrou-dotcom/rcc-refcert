# Analyze your own finite-control model

This guide walks through two runnable Python examples for building custom
`FiniteControlModel` instances, verifying Bellman–Choi (H.3) and
reference-potential (H.4) certificates, binding verified constants to
terminal-state bounds, and sharing results in `.rccbundle` archives.

In the [first example](#run-the-first-example), a single qubit alternates
between damping and pumping: the local gain–cost test (H.70) fails, yet a
global H.3 certificate still verifies a valid reference bound. In the
[second example](#cyclic-noisy-reset-register), an H.4 certificate supplies a reference bound for a four-qubit
reset register. Combining it with either the exact target spectrum or
simulated counts rules out preparations costing fewer than two slots.
The [exact cost analysis](COST_AND_WINDOWS.md#a-complete-cost-task)
uses the allowed actions to establish the five-slot optimum.
Both examples use NumPy and the public Python API.

Use finite, nonnegative real scalars for the H.3 constant and H.4
coefficients. Python integers and floats and NumPy integer and floating
scalars up to 64 bits are supported within the binary64 range. Matrices
may have complex entries. Extract a scalar from a zero-dimensional array
before verification. See the [model guide](MODEL_GUIDE.md) for the full construction rules.

For complete-target preparation checks, exact cost intervals and subsystem
profiles, continue to [preparation costs and complexity profiles](COST_AND_WINDOWS.md). Existing
`FiniteControlModel` objects can also be exported for
[numerical candidate diagnostics](COST_AND_WINDOWS.md#numerical-models-and-candidate-diagnostics).

## Run the first example

Follow the [source quickstart](../README.md#install-from-source), then run
these commands from the checkout root:

```bash
.venv/bin/python examples/custom_model_workflow.py --bundle alternating.rccbundle
.venv/bin/python -m rcc_refcert bundle verify alternating.rccbundle
```

On Windows, use `.venv\Scripts\python.exe` for both commands.

The example builds a **Bellman–Choi certificate (H.3)**, a set of matrices
used to bound the code-weighted sum of terminating outputs relative to the
reference.
Expect `candidate_ready` and an H.3 `pass`. In this model the global H.3
certificate succeeds even though the local gain–cost test (H.70) fails.
The second command verifies the saved inputs afresh. Choose an unused
output filename for each analysis; existing bundles are preserved.

## Declare the model

[`custom_model_workflow.py`](../examples/custom_model_workflow.py) constructs a
single qubit with two syntax phases. At either phase, `0` halts and `1`
continues. The continuing channel damps the qubit with probability $3/5$ in
phase A and pumps it with probability $1/5$ in phase B. The initial and reference
states are both $I/2$.

Each `Action` carries its physical, unweighted Kraus operators. The interpreter
applies the codeword weight once. Changing a successor changes the dynamics,
even if the resulting syntax graph remains structurally valid. The
[model guide](MODEL_GUIDE.md) gives the full construction rules, including
rectangular Kraus operators and direct-sum control blocks.

The alternating model has terminating semidensity
$\mathrm{diag}(29/46,17/46)$ and analytic minimum reference constant
$C_*=29/23$. The two local H.70 sums are $1.3$ and $1.1$, both above the
threshold of one. H.3 takes account of the alternating dynamics and certifies
a single constant for the full terminating output.

## Prepare and verify a candidate

Call `prepare_bellman_choi(model, tol=..., limits=...)` to construct a
Bellman–Choi candidate. The helper solves a linear system when the model's
full transient evolution is stable. It returns a `CandidatePreparation` with
the candidate, diagnostics and a resource estimate. Read its status before
passing the candidate to the verifier:

| Status | Meaning | Next step |
|---|---|---|
| `candidate_ready` | A finite H.3 candidate and its proposed constant were constructed | Run the independent verifier |
| `invalid_model` | The declared structure or channels failed validation | Correct the reported input |
| `not_applicable` | The full-space stable inverse does not apply | Supply a separately derived candidate or choose an applicable route |
| `inconclusive` | Numerical work did not resolve a usable candidate | Inspect the diagnostics and numerical conditioning |
| `resource_limit` | The request exceeds its declared computation budget | Reduce the problem or explicitly change the budget |

The central sequence in the example is:

```python
from examples.custom_model_workflow import build_model
from rcc_refcert.candidate import prepare_bellman_choi
from rcc_refcert import verify_bellman_choi

model = build_model()
prepared = prepare_bellman_choi(model)
if prepared.certificate is None:
    raise RuntimeError(prepared.diagnostics)
report = verify_bellman_choi(model, prepared.certificate)
print(report.outcome.value, report.constant)
```

After verification passes, `report.constant` gives the usable numerical
upper constant. Here it is approximately `1.26086956534`; the analytic
$29/23$ is a separate comparison. The saved bundle contains the actual candidate
and numerical inputs.

The helper constructs a candidate when the full transient space is stable.
If a recurrent nonhalting sector prevents that construction, the verifier can
still test a separately supplied Bellman–Choi or reference-potential
certificate (H.3/H.4).

## Cyclic noisy-reset register

Run the second example from the checkout:

```bash
.venv/bin/python examples/cyclic_reset_workflow.py --bundle cyclic-reset.rccbundle
.venv/bin/python -m rcc_refcert bundle verify cyclic-reset.rccbundle \
  --output cyclic-reset-verification.json
```

[`cyclic_reset_workflow.py`](../examples/cyclic_reset_workflow.py) declares four
qubits and four distinct physical channels: identity with halt, Pauli Z on the
first qubit, and two noisy resets of that qubit followed by a rotation that
moves it to the last position. The reset biases are $19/20$ and $1/20$. Each
instruction, including halt, has a two-bit codeword and costs one atomic slot.
A reset and its rotation form one primitive operation in this model.
A hardware gate decomposition would define a different cost problem.

The reference and initial state are $\sigma = I/16$. The complementary resets have a
reference-preserving average. The weighted halting image is $\sigma/4$ and the
weighted continuation image is $3\sigma/4$. These relations supply the explicit
reference-potential candidate (H.4) used in the script. Its verifier returns
a conservative upper constant close to `1.00000000010`.

The fixed model supplies the external premises recorded in the task:

- **Reference consistency (RCon):** the initial state and reference are $I/16$; the effective output is
  the same register, with unconditional readout. The complete four-channel
  action set and one-slot resource rule are fixed before the target. The
  channel average also preserves the reference.
- **Faithful transcription (TC):** every admitted instruction, including halt, is charged one slot and
  receives exactly two transcript bits; hence an $L$-slot program has length $2L$.
  The complete history domain consists of finite sequences of the three
  continuing actions followed by halt. The final halt codeword delimits the
  program, so no separate length header is needed in this declared syntax.
- **Reference admissibility (RA):** the explicit reference relations give terminal reference semidensity
  $\sigma$ for this finite model. The numerical task uses the independently
  verified upper constant. Any claim for a wider model family requires its own
  uniform argument.

The target is the fourfold product of $\mathrm{diag}(19/20,1/20)$ at trace
distance tolerance $1/10$. Its spectrum is supplied as exact rational numbers.
The counts path uses a clearly labeled synthetic fixture: 815 hits in 1,000
trials for a rank-one projector, with statistical failure budget $0.01$. The
script binds the numerical constant before freezing that fixture's protocol.
Real data must retain the actual protocol fixed before acquisition.

Both paths produce an integer lower bound of **two atomic slots**. Four
reset-0 instructions followed by halt give a feasible five-slot program.
The [exact gain and candidate workflow](COST_AND_WINDOWS.md#a-complete-cost-task)
certifies matching five-slot endpoints at tolerance $1/10$. Even at tolerance
$11/25$, [five slots are necessary](COST_AND_WINDOWS.md#why-five-slots-are-necessary).
Fewer than four resets leave a uniform qubit marginal at trace distance
$9/20$ from the target marginal.

## Adapt the examples to your inputs

Begin with one channel parameter. Keep the two-phase control language and
reference state, change the damping probability from $3/5$ to $2/5$, and save
the result under a new name:

```bash
.venv/bin/python examples/custom_model_workflow.py --p 2/5 --bundle alternating-p-2-5.rccbundle
.venv/bin/python -m rcc_refcert bundle verify alternating-p-2-5.rccbundle
```

The script reports `parameters: {"p": "2/5", "q": "1/5"}`, the analytic
reference constant `307/264`, and an H.3 `pass` with numerical upper constant
approximately `1.162878788`. The local H.70 sums become `1.2` and `1.1`;
that sufficient route still fails. This calculation establishes reference
domination for the modified model. A target-state cost bound additionally needs
the task declarations in step 3 below.

Both `--p` and `--q` accept rational probabilities in $[0,1]$. The analytic
comparison is recalculated from these parameters, and the bundle preserves
the resulting channels. An existing destination produces a short diagnostic
and exit code `2`; choose an unused `--bundle` path and run again.

For a different physical model:

1. Start from `build_model()` and replace the channels, control spaces,
   codewords, initial state, and reference state together. The
   [model guide](MODEL_GUIDE.md#construction-rules) defines their consistency
   requirements. Run `require_valid_model` on the resulting declaration.
2. Prepare a supported H.3 candidate or supply your own H.3/H.4 proof object.
   Use the matching verifier and inspect its outcome and usable upper constant.
3. For a target-state bound, supply your own target, cost convention, and
   physical/transcription arguments. The cyclic example's `task_declaration`
   and `build_requests` show how these inputs connect through
   `with_reference_certificate`. Replace the example's exact spectrum or
   synthetic dataset with inputs satisfying the
   [terminal-state contract](TERMINAL_BOUNDS.md). A counts protocol must be
   fixed before acquiring the associated data.
4. Save a new bundle and follow the
   [recipient workflow](ANALYSIS_BUNDLES.md#reverify-a-bundle-you-received).
   Check the fresh result and its historical-support status together.

The two examples supply model-specific certificates and physical arguments.
Changing their channels or cost rules requires corresponding new arguments.
For a study of reference domination alone, omit terminal-state requests and
share a certificate-only bundle.

## Read unresolved numerical results

The register's H.4 candidate passes with the default tolerance. Its full-space
H.3 candidate illustrates a different numerical behavior:

```bash
.venv/bin/python examples/cyclic_reset_workflow.py --diagnose-h3
.venv/bin/python examples/cyclic_reset_workflow.py --h3-tolerance 1e-8
```

The first command preserves the default H.3 `inconclusive` result. Local
checks pass, but the propagated error correction estimate, approximately
$6.6\times10^{-9}$, exceeds the default budget $10^{-10}$. The second command
additionally evaluates an explicitly chosen larger error budget. It retains
the default result and reports the new conservative constant separately.
Both calculations use binary64 arithmetic.

The examples export the H.4 route for the register. A different route or
tolerance should be recorded as a distinct analysis with its own inputs.

### Bind a numerical reference to a terminal task

Use `from rcc_refcert import with_reference_certificate` to carry an H.3 or
H.4 upper constant into a bound. For a uniform reference of dimension `d`,
construct the model with `np.eye(d) / d`. The adapter binds the actual matrix
entries. In dimension six, renormalizing this matrix by its floating-point
trace changes entries by about 2.8 × 10⁻¹⁷. Rebuild the model with the canonical
reference and verify the certificate again before freezing the measurement
protocol. A genuinely nonuniform reference, such as a Gibbs state, can go
through direct H.3/H.4 verification. The terminal adapter currently implements
the uniform-reference contract.

For an identity channel with equal continuation and halt weights, the automatic
H.3 candidate at dimensions eight and nine needs constant corrections of about
2.33 × 10⁻¹⁰ and 3.73 × 10⁻¹⁰. Both exceed the default threshold near 10⁻¹⁰.
The diagnostic reports the propagated error bound and the threshold
`tol * max(1, candidate_constant)`. In these examples, repeating verification
with an explicit `tol=1e-9` accepts a conservative upper constant that includes
the reserved numerical allowance. At dimension sixteen this candidate needs
about 3.73 × 10⁻⁹. Alternatively, on that same identity model the Choi envelope
$J(\mathrm{id}) + I_{d^2}/(8d)$ with a proposed constant of 1.25 has enough
slack to pass at the default tolerance. Choose the proof or tolerance for the
model at hand. The bound records the verified upper constant, tolerance and
numerical evidence level.

## Choose a computation budget

`ComputationLimits` controls the explicit algorithms. H.3 and H.4 direct
verification and `with_reference_certificate` use a shared certificate
preflight. The full-space candidate constructor also checks its dense linear
system. Each estimate counts the matrix elements or operations for that calculation.
Peak memory and elapsed time also depend on the solver and environment.

At five qubits the default budget already stops the full-space construction.
A compact H.4 certificate for the same model can still fit its verification
budget.

`resource_estimate` is diagnostic: counts through 256 bits remain integers;
larger counts are strings reporting their bit length and explicitly omitting
the decimal expansion. Admission checks still compare exact integers. Direct
verifiers raise `ResourceLimitError`, whose `estimate` and `limit` attributes
retain those exact integers, while its message uses the same bounded summary.

## Share the analysis

An analysis bundle carries the original model and proof arrays, control
settings, bound requests, and historical results. The recipient can verify it
with the installed package and the bundle alone. The alternating example
exports a certificate-only bundle; the register includes both terminal-state
requests. See [Analysis bundles](ANALYSIS_BUNDLES.md) for historical comparison,
counts handling, and the distinction between matrix revalidation and scalar
replay.
