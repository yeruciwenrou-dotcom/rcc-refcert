# Model proof worksheet

This worksheet records the preparation model, its budget bound, and the
evidence for a particular acquisition. The first six entries specify the
resources, cost rules, and proof. The last entry connects that proof to
a measurement.

The table uses the built-in pure-reset model on a fixed-width register
with a uniform reference. The [modeling guide](AGENT_GUIDE.md) explains how
to choose probes. The [Baihua example](EXPERIMENTAL_METHODS.md#work-one-budget-back-to-its-physical-meaning)
applies the bound to 104 qubits and derives the required calibration precision.

| Entry | Filled example |
| --- | --- |
| Supply and reference | Three qubits initially in the maximally mixed state, σ = I/8. The output is the normalized state on those same three qubits. |
| Free operations | Fixed-width unital CPTP maps, including permutations and their classical mixtures. Each preserves σ and operator order. |
| Cost | One reset of one qubit to a pure state costs one slot. At most k slots on each path. |
| Domination | A pure reset maps σ to a state bounded above by 2σ. Positivity then propagates ρ ≤ 2ᵏσ through every free map and paid reset. Applying the same effect gives p(target event) ≤ 2ᵏ p(reference event) for an in-budget prepared state. Trace-distance tolerance ε adds at most ε to the target effect response. |
| Closure of the resource accounting | Fixed input supply, fixed output width, no free pure ancillas, no selective postselection. Changing the supply or cost changes the envelope that must be proved. |
| Qualification and source | The preceding induction proves the stated model. For an external model record its own proof, the class of preparations covered, the assumptions and the supporting finite checks. |
| Acquisition-specific evidence | Bind the effective measurement, named-bit mapping, target, batch and reference arms to this run. Supply independent bias bounds and their joint failure risk for a model decision. |

The [filled machine worksheet](model-proof-reset.json) follows the [worksheet schema](model-proof.schema.json). The schema requires the cost quantifier, output, free-ancilla policy and postselection policy. The built-in qualification matches the specified uniform fixed-register reset model. A completed external worksheet records the author's independent qualification and its source. The mathematical argument establishes the envelope. The built-in reset calculator accepts the fixed model and its own uniform reference.

The [damping and pumping example](../examples/custom_model_workflow.py) builds a `FiniteControlModel` and validates its channels. The local gain–cost test fails in both phases, yet the global Bellman–Choi certificate passes. Use its matrices, actions and proof as appropriate to your model. For a column-stochastic diagonal action $P$ of dimension 1–16 and multiplier $f \ge 1$, [the exact column check](../examples/check_diagonal_action.py) returns the violating indices of $P\sigma \le f\sigma$. A violation is a concrete counterexample. A successful check covers the specified action on the stated reference; qualify a family by supplying its proof for all admissible actions and compositions.

Both links above open scripts included in the installation. In a working directory on macOS or Linux, run the commands below. In other shells, pass the two linked script paths directly to Python. The diagonal example checks the uniform two-state reference after a reset. The damping and pumping example builds a certificate that you can verify in a separate process.

```sh
examples="$(dirname "$(rcc-refcert guide)")/../examples"
python "$examples/check_diagonal_action.py"
python "$examples/custom_model_workflow.py" --bundle alternating.rccbundle
rcc-refcert bundle verify alternating.rccbundle
```

In an unpacked source tree, use `python examples/check_diagonal_action.py` and `python examples/custom_model_workflow.py --bundle alternating.rccbundle`.


## Attainable accuracy in the fixed-width reset model

For a register of $n$ qubits, resetting $\min(k,n)$ distinct qubits of the uniform input prepares a uniform state on a subspace of rank $r=2^{\max(n-k,0)}$. Given a pure target, rotate that subspace by a free unitary so that it contains the target. Their trace distance is exactly $1-1/r$. For a mixed target, mix these rotations with its spectral weights. This random-unitary channel is free, the trace distance is convex, and every branch uses at most $k$ paid pure resets. Thus $\epsilon\ge 1-1/r$ guarantees a preparation within budget for **every** target. Conversely the operator envelope bounds the probability of any pure-target projector by $1/r$, so a pure target can attain this worst-case error.

With a uniform reference on $n$ qubits, any physical state obeys $\rho \le I = 2^n\sigma$, so its target and reference responses to a common event always satisfy $p_T\le 2^n p_R$. When RefCert checks this all-state consistency bound against data, it adjusts the statistical endpoints by the directional measurement biases on the joint confidence event, without subtracting $\epsilon$. The tolerance $\epsilon$ enters separately when asking which in-budget protocols could approximate the target. The all-target construction above is deterministic model information; its validity carries no sampling failure probability.

**Second acquisition.** From the [task-count example](AGENT_GUIDE.md#test-a-budget-with-task-counts), export the verified definitions with `rcc-refcert bundle scaffold-next first.rccbundle --out next`. Keep the model, reference, event and their digests. In the generated request, specify the new target, tolerance, bit mapping, reference pairing, sampling design and task histograms. Obtain new transfer evidence for the new acquisition.
