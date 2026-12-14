# Model guide

This guide shows how to build and audit a `FiniteControlModel` in Python.
Declare syntax states, physical channels, and reference states, then check
resource limits, verify H.3 and H.4 certificates, and test the H.6 gain–cost
condition. The final step turns the model into a reusable reference case.

## What a model lets you study

A `FiniteControlModel` specifies the physical channels, control flow, and
code length of each action, letting you compare how much structure each
operation can generate relative to the reference against its assigned
cost. For a process with reset, feedback, or loops, follow the branches to
their terminating outputs and combine them with their physical probabilities.
The [model worksheet](MODEL_PROOF_OBLIGATION.md) connects those choices to
the preparation protocol.

The audit shows which actions concentrate output weight most strongly
relative to the reference and whether their code lengths cover that gain.
Even when the local test fails, a global certificate can still bound the
combined output of all halting programs in the same model. The
[alternating-qubit example](CUSTOM_MODELS.md#prepare-and-verify-a-candidate)
shows both results side by side. Extending such a bound across a family of
models calls for an argument that applies at every size.

Formally, the model is a finite prefix-coded syntax graph whose actions carry
total quantum channels between transient control blocks or into a common
halting output space.

The syntax code supplies the program weight. Kraus operators supply the physical
Born weight. The package keeps those two sources of weight separate.

## Research workflow

For a runnable path through candidate preparation, verification, target-state
bounds, and evidence sharing, follow the [custom-model guide](CUSTOM_MODELS.md).
The sections below define the model objects and their audit semantics.
For explicit preparation candidates and subsystem trajectories, see the
[preparation costs and complexity profiles guide](COST_AND_WINDOWS.md).

1. Identify the physical origin of the reference and the resources it supplies;
   declare the reference state and transient control spaces.
2. Declare the available actions, physical channels, and prefix codewords.
3. Run the model audit to obtain the terminating output and fixed-model checks.
4. Inspect which actions produce large reference gains.
5. Compare the current code lengths with the gain–cost condition.
6. Test a supplied certificate or the suggested sufficient re-encoding.
7. For a supported terminal-state task, combine the model declaration with an
   exact target spectrum or a predeclared fixed-projector acquisition protocol.

The local code-weighted gain–cost test (H.70) is sufficient for the chosen
envelope construction. Its failure can coexist with a passing Bellman–Choi or
reference-potential certificate (H.3/H.4) for the original model. If you adopt
the suggested prefix code (H.76), recheck the resulting model and its
transcription calibration: the new code weights change the program prior.

## A complete two-action model

Install the package from the repository root using the
[quick-start instructions](../README.md#install-from-source), then run this example with
the installed environment's Python interpreter or the **Python (rcc-refcert)**
notebook kernel.

This model either continues with the identity channel or halts with the identity
channel. Both codewords have length one, so each syntax action receives weight
`1/2`.

```python
import numpy as np

from rcc_refcert import Action, FiniteControlModel, audit_model, require_valid_model

identity = np.eye(2, dtype=complex)
reference = identity / 2

model = FiniteControlModel(
    syntax_states=("s",),
    control_dims={"q": 2},
    actions_by_syntax={
        "s": (
            Action(
                name="continue",
                codeword="1",
                successor="s",
                continue_kraus={("q", "q"): (identity,)},
            ),
            Action(
                name="halt",
                codeword="0",
                successor=None,
                halt_kraus={"q": (identity,)},
            ),
        )
    },
    start_syntax="s",
    initial_blocks={"q": reference},
    output_dim=2,
    reference_state=reference,
    name="identity-or-halt",
)

require_valid_model(model)
result = audit_model(model)

print(result.realization_outcome.value)
print(result.fixed_model_domination.constant)
```

The model prints `pass` and a domination constant numerically equal to `1`.

## Construction rules

### Syntax and codewords

Every syntax state declares a nonempty set of actions. Its codewords must be
nonempty binary words and prefix-free within that state. `successor=None` marks
a halt action; any other successor must name a declared syntax state.

### Physical channels

Kraus matrices are the unweighted physical channel. For every source control
block, each action must provide a complete trace-preserving map:

- a continuing action maps that source into one or more declared target control
  blocks;
- a halt action maps that source into the common output space.

Rectangular Kraus matrices are allowed. Their shapes follow the declared source
and target dimensions.

Every declared branch must contain at least one Kraus operator. Omit a
continuing branch to represent a zero map; empty tuples are rejected during
model validation.

### Initial and reference states

`initial_blocks` are placed at `start_syntax` and must have total trace one. The
reference state is a full-rank density matrix on the declared output support.
If the mathematical reference is rank-deficient in a larger ambient space,
reduce the model to its support before construction.
Terminal-state tasks additionally require the uniform reference on that support.

## Audit workflow

`audit_model` performs the model-level chain:

1. validates the structural and channel contract;
2. compares path enumeration with block-map realization through `max_depth`;
3. computes the partial semidensity through `max_transient_steps` continuation
   steps;
4. attempts the full-space linear fixed point (H.2);
5. evaluates the minimum reference-domination constant (H.34) when the linear
   output is valid and its propagated error estimate meets the requested
   precision, then checks the reference scaling.

```python
result = audit_model(
    model,
    max_depth=8,
    max_transient_steps=16,
    tol=1e-10,
)
```

The least fixed-point semantics is primary. At the spectral-radius boundary,
`linear_fixed_point_outcome` and `domination_outcome` are `not_applicable` and
`inconclusive`, respectively. `truncated_output` remains available as a
finite-depth diagnostic, while H.34 awaits the completed semidensity. If the
linear output is invalid or its propagated error is unresolved, both outcomes
are `inconclusive`; the finite-depth result and raw computed output are retained.
Reference scaling can leave H.34 inconclusive even when H.2 passes. H.34's
`constant_estimate` remains a point estimate, while `constant` is available
only when its checks pass. The [output contract](OUTPUT_CONTRACT.md) explains
the diagnostics and the upper constants provided by H.3 and H.4.

### Numerical and resource limits

The caller's `tol` is used throughout the model audit and its semantic
calculations. H.2 checks an absolute output-error estimate against `tol`;
H.34 checks its propagated constant-error estimate against
`tol * max(1, constant_estimate)`. These working-precision diagnostics can
conservatively leave valid models unresolved.

Action weights use normal binary64 values, so action codewords are limited to
1022 bits. Explicit program enumeration applies the same limit to accumulated
codewords. Unsupported lengths raise `ModelValidationError` or
`NumericalRangeError`; detected underflow during program weighting also raises
`NumericalRangeError`.

By default, an audit permits at most 100,000 enumerated syntax-tree node visits
across its depth checks, and 1,048,576 complex elements in the combined
transient and halt matrices. Prefixes that never halt count toward the
enumeration budget. The matrix limit counts the arrays before allocation.
Copies and solver workspace can raise peak memory use above that estimate.

```python
from rcc_refcert import ComputationLimits, ResourceLimitError

try:
    result = audit_model(
        model,
        max_depth=4,
        limits=ComputationLimits(
            max_enumeration_nodes=100_000,
            max_matrix_elements=1_048_576,
        ),
    )
except ResourceLimitError as error:
    print(error.outcome.value, error.resource, error.limit)
```

`ResourceLimitError` refuses the requested audit before the expensive work.
Its `outcome` is `inconclusive`; `resource`, `estimate`, and `limit` identify
the budget. Counting stops once a limit is exceeded, so `estimate` may be a
capped count. Reduce the requested depth or explicitly raise the relevant
budget. The low-level enumeration, matrix, and linear fixed-point functions
also accept `limits`.

Direct H.3 and H.4 verification accept the same `limits` argument as
`with_reference_certificate`. They share a certificate preflight that counts
the supplied arrays, route-specific operator blocks, output, and correction
system before expensive verification. The binding adapter retains its existing
`BudgetError` exception for budget refusals. The
[custom-model workflow](CUSTOM_MODELS.md#choose-a-computation-budget) explains
why a compact certificate can remain affordable when full-space construction
exceeds its budget.

## Supplying proof objects

The verifier functions accept explicit mathematical candidates:

- `verify_bellman_choi(model, certificate)` for Bellman–Choi certificates (H.3);
- `verify_reference_potential(model, certificate)` for reference-potential certificates (H.4);
- `analyze_reference_gain_cost(model, theta)` for local gain–cost analysis (H.6).

Candidates may be derived analytically or produced by a separate optimizer.
The bundled factories in `rcc_refcert.examples` show proof objects for both the
one-block and multiblock cases.

Inspect each report's `outcome` before using its `constant`. For H.3 and H.4,
the returned constant includes the numerical correction budget, while
`candidate_constant` retains the original proposal. A local residual check can
pass yet leave the final error budget inconclusive, particularly for slowly
halting dynamics. Such a report has `constant=None`; its checks explain the
unresolved correction.

To use an H.3 or H.4 proof object in a terminal-state task,
`rcc_refcert.bounds.with_reference_certificate` verifies it against the actual
model and transfers only a passing report's usable `constant`. The task must
match the model identity, dimension, and uniform reference. Preserve the
physical and transcription arguments alongside the task. Then freeze the counts protocol.
The [terminal-state guide](TERMINAL_BOUNDS.md#connect-an-h3-or-h4-proof-object)
includes a runnable certificate-to-bound example and explains the adapter's
numerical evidence and required inputs.

For stable full-space models, `prepare_bellman_choi` prepares a candidate and
reports construction diagnostics. Verification remains an explicit subsequent
step. The [custom-model workflow](CUSTOM_MODELS.md) demonstrates a model whose
local H.70 test fails while a global H.3 certificate succeeds.

To share a complete numerical analysis, use an
[analysis bundle](ANALYSIS_BUNDLES.md). It retains the original model and proof
arrays, numerical controls, and any supported terminal-state requests so a
recipient can reverify them independently of the model-building script.

## Turning a model into a reference case

`audit_case(get_case(NAME))` is the stable case-level interface. Bundled cases
pair a model with its proof-object factories, paper references, and expected
outcomes. A new public case earns its place by exposing a distinct mathematical
mechanism or convention risk.

Before adding a case, run the model directly, add one controlled negative test
for every convention it is meant to protect, and decide whether a failed check
is an error, an expected sufficient-route failure, or a genuine boundary.
