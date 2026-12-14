# Model a preparation and choose a probe

This guide shows how to build a Reference-Contingent Complexity (RCC) model from an experimental protocol, choose a measurement that places a lower bound on optimal quantum circuit complexity, test a preparation budget from task counts, and carry verified definitions into later acquisitions. Once your protocol is expressed as a structure-fair RCC model, a single prespecified final-state event can exclude every circuit within a budget without full state tomography or global circuit optimization. Comparing a feasible circuit against that certified lower bound on the same physical cost scale then bounds potential savings or proves optimality. Use `--defs-dir` with `bound counts` to reuse a JSON library of models, references, and events across acquisitions. Keep a separate library of window probes by saving the output of `probe export`.

This guide, its structured proof worksheet, and its editable JSON templates are designed so you can work through them yourself or hand them to your own AI agent. RefCert checks the numerical certificates and bounds independently, while physical assumptions remain anchored to your apparatus records.

## Start with the materials you have

| Materials in hand | Where to begin |
| --- | --- |
| Apparatus description, control protocol or calibration records | [Build the preparation model](#model-the-preparation). Identify the initial resources, the cost unit and the physical argument that limits what a circuit can produce. |
| Candidate states or measurements | [Choose a window or probe](#choose-a-window-or-design-a-probe). Look for a measurement on which the candidate preparations make different predictions. |
| Task-level counts from a device | [Test a preparation budget](#test-a-budget-with-task-counts). Match the model and its predicted limit to the event your instrument recorded. |
| A circuit that prepares the target | [Compare its cost with the lower bound](#compare-a-lower-bound-with-a-feasible-preparation). Matching endpoints establish the optimum. |
| A verified result from an earlier run | [Reuse the definitions in a new batch](#reuse-a-model-in-a-new-acquisition). Identify which assumptions and calibrations still apply. |

<a id="build-a-reference-model-entry"></a>

## Model the preparation

Start with the laboratory protocol. RCC's principle of structural fairness requires the reference to account for structure the apparatus already supplies. Identify that background independently of the target, and use the same resource and cost rules for every candidate preparation. The [model proof worksheet](MODEL_PROOF_OBLIGATION.md) records three parts of the argument.

1. **Specify the task.** State the initial resources, including auxiliary systems, and give the physical source of the reference. Define the target output, the success condition and the allowed error. If some trials are discarded, record which outcomes are retained and which paths the cost limit covers.
2. **Define the cost.** List the allowed operations, which are free and how the others are charged. Cite the protocol or calibration behind each assumption. In a reset experiment the budget may count pure resets. A state-side RCC reading uses R-structons ($\mathrm{st}_R$), with the information per unit fixed by the control bandwidth.
3. **Derive a limit that holds throughout the budget.** For the chosen measurement, establish how large its response could be for *any* allowed preparation costing at most $k$. A lower-cost circuit reproducing the data is a reason to reconsider the proposed exclusion. Ruling out one such circuit still leaves the others to be considered.

A circuit diagram may begin with a qubit in $|0\rangle$ even when the laboratory protocol begins one step earlier, with a paid reset. If the apparatus supplies a pure auxiliary qubit as an initial resource, a free swap can already transfer that purity to the register. Consult the initialization record to decide which model describes the preparation under study.

For example, the built-in pure-reset model starts with a fixed register in the uniform state $\sigma$. Free operations preserve $\sigma$, each single-qubit pure reset costs one slot, and all trials are retained. For any output $\tau$ obtainable with at most $k$ resets on every path, the model gives $\tau\leq 2^k\sigma$. A common measurement event $E$ therefore has probability at most $2^k p_\sigma(E)$ on that output. If the output is within trace distance $\epsilon$ of the target, the target event probability can exceed that limit by at most $\epsilon$.

Before collecting counts, look for an event the target is expected to produce more often than the budget permits, with enough margin to resolve the difference at the available precision.

Keep the model and its proof together. When another target uses the same initial resources, operations and cost rules, the verified reference bound carries over. The new target supplies its own final-state evidence. If the protocol changes, check which steps of the proof still apply. The [experimental design guide](EXPERIMENTAL_METHODS.md#work-one-budget-back-to-its-physical-meaning) shows how a five-reset test sets the required precision of a reference calibration.

Run the following in a working directory to obtain the worksheet and its schema.

```sh
rcc-refcert bound template model-proof > my-model.json
rcc-refcert bound template model-proof-schema > worksheet-schema.json
```

If your apparatus supplies different resources, record the revised assumptions and their proof in the worksheet. The built-in reset calculator uses the model above. For a finite-control model with your own channels and actions, the [custom-model example](CUSTOM_MODELS.md) shows how to construct and verify its reference certificate. Mark any assumption still awaiting evidence so the result can be read conditionally on it.

<a id="build-a-window-or-probe-entry"></a>

## Choose a window or design a probe

The model tells you what every circuit within budget can do. A probe tells you which distinctions a measurement can resolve. Keep a separate library of probes with the predicted responses, a successful control, and a case each probe misses.

For each probe, record the reference and scale, subsystem or basis, event, and decoding rule. Before reuse, check the subsystem labels, dimensions, and measurement basis. For hardware data, also check the measured qubits, bit order, and which outcomes come from the same shot. A probe that needs XX measurements can suggest the next experiment when only Z counts are available. [Compare five experimental designs](EXPERIMENTAL_METHODS.md#choose-a-comparison-that-answers-the-question)

**On a large register.** Use the [Baihua and Shenglian protocols](EXPERIMENTAL_METHODS.md#measuring-large-quantum-circuits) to check a window under simultaneous readout, choose a threshold from pilot data and allocate independent tasks between target and reference.

**With a known probe.** The installed four-qubit example compares two Bell pairs with a GHZ state. Run it in a fresh directory.

```sh
rcc-refcert probe list
rcc-refcert probe show w1-quantum-organization
rcc-refcert probe export w1-quantum-organization > windows.json
rcc-refcert window analyze windows.json --bundle windows.rccbundle
rcc-refcert bundle verify windows.rccbundle
```

At the default bandwidth of two bits per R-structon, both states give a global reading of 2 $\mathrm{st}_R$. Keeping qubits 1 and 2 gives 1 and 0.5 $\mathrm{st}_R$ respectively. Keeping qubits 1 and 3 gives 0 and 0.5 $\mathrm{st}_R$. The choice of subsystem reveals a difference the global reading misses. These values use the supplied density matrices and their tensor order. With hardware histograms, choose windows supported by the measured bases and joint outcomes.

**Without an established probe.** Construct a low-cost preparation that could explain the existing measurements. Look for a setting in which it and the proposed target predict different responses. For example, a positive-phase GHZ state and its fully dephased mixture have identical Z-basis populations, but different all-X parity probabilities. If the existing records suggested the new probe, test it on an independent acquisition.

### Can the Z histogram distinguish these two preparations?

Start with two uniformly mixed qubits. Reset the second to zero and apply CNOT from the first to the second. This one-reset circuit produces an equal mixture of 00 and 11. Its complete Z histogram matches that of the Bell state $|\Phi^+\rangle$. Measuring X on both qubits separates the two preparations. The probability of even parity is one half for the mixture and one for the Bell state.

To test *every* one-reset preparation, use the even-parity projectors in both ZZ and XX. They commute, and the projector onto their common passing subspace is the Bell projector. Its probability is at least $p_{ZZ}+p_{XX}-1$, where each term is the even-parity probability in that setting. The uniform reference gives the Bell projector probability $1/4$, so one reset permits at most $1/2$. Ideal Bell data give 1 and exclude the one-reset budget for any trace-distance tolerance below $1/2$.

In the laboratory the two settings can use separate batches of the same preparation. Each parity requires two bits from the same shot. Calibrate the two measurements and use simultaneous lower confidence bounds for their probabilities, with the error risk allocated across both settings.

<a id="start-with-your-task-counts"></a>

## Test a budget with task counts

For the fixed reset model, first run the included synthetic acquisition in an empty directory.

```sh
rcc-refcert bound template task-counts > batch1.json
rcc-refcert bound counts batch1.json --bundle first.rccbundle
rcc-refcert bundle verify first.rccbundle
```

The event is the joint outcome `11`. Its mean frequency over tasks is $27/32$ for the target and $1/4$ for the reference. At tolerance $1/20$ the observed target frequency exceeds twice the reference frequency plus the tolerance. With only two tasks per arm, however, the statistical endpoints leave the one-reset budget open. The template records a retrospective analysis.

For **your own counts**, save a separate copy of the task-counts template as `request.json`. Set the target, width, budget and tolerance for your preparation. Enter the measured event, bit mapping, sampling design and timing for this acquisition. Replace the synthetic `sampling.selection_source` with the record of how you chose the event. If you cannot establish that it was fixed before acquisition, set `sampling.event_selection_mode` to `exploratory`. Before importing a CSV, omit `observations.tasks` or set it to `[]`. This example has one row per observed joint outcome for each task.

```csv
task_id,arm,bitstring,count
T1,target,00,1
T1,target,11,2
R1,reference,00,1
R1,reference,10,7
```

Save the rows as `counts.csv`, then import and verify the batch.

```sh
rcc-refcert bound counts request.json \
  --counts-csv counts.csv --details --bundle batch.rccbundle
rcc-refcert bundle verify batch.rccbundle
```

Before interpreting coverage, check the task IDs and shot counts in both arms against the acquisition plan. Keep each task's full histogram and original shot count. The calculation gives each task equal weight even when their shot counts differ. If the readout protocol randomized bit flips, undo each declared mask in the recorded bit order before combining counts. Use the mask for each shot, or relabel the bins of a task that shared one mask. Retain the raw records. Pulse errors and state-dependent readout require separate calibration.

Read the target lower endpoint $L_T$ and the reference upper endpoint $U_R$ for the same event in the detailed report. For machine-readable endpoints, use `--format json` and read `target_lower` and `reference_upper`. At budget $k$, the statistical margin is $L_T-\epsilon-2^k U_R$. Physical exclusion requires the model to apply to the preparation and an independent bound on the weighted directional bias $d_T+2^k d_R$ strictly below this margin, where $d_T$ bounds how much the observed target response can overstate the model response and $d_R$ bounds how much the observed reference response can understate it.

- **Wide sampling intervals.** More independent tasks can sharpen the endpoints.
- **High reference response.** If even exact probabilities would leave the budget open, choose a more discriminating event.
- **Positive margin with unknown bias.** Calibrate the measurement before drawing a physical conclusion.

Use `bound plan` for independent shots or the `plan-tasks` template and `bound plan-tasks` for independent tasks. [Sampling assumptions and worked examples](REPLAY_RESEARCH_INPUTS.md#test-a-reset-budget-and-reuse-its-definitions)

## Compare a lower bound with a feasible preparation

A verified circuit that reaches the complete target within tolerance supplies an upper bound on the optimal cost. Compare it with the lower bound for the same initial resources, operations, target, metric, tolerance and cost unit. A circuit can reproduce a measured window while missing the full target.

In a fresh directory, run the exact four-qubit cyclic-reset example.

```sh
rcc-refcert cost template cyclic-reset > cost.json
rcc-refcert cost analyze cost.json --bundle cost.rccbundle
rcc-refcert bundle verify cost.rccbundle
```

At the default tolerance of `1/10`, every successful preparation costs at least five atomic slots, including halt. A verified five-slot circuit reaches the target, so five is optimal. In a fresh copy of the request, set `epsilon` to `"11/25"` and rerun with a new bundle name. The interval becomes [4, 5]. The general certificate leaves a one-slot gap. In this model, [the marginal of a qubit left untouched by resets](COST_AND_WINDOWS.md#why-five-slots-are-necessary) proves that five slots are still necessary.

<a id="take-a-verified-definition-into-the-next-batch"></a>

## Reuse a model in a new acquisition

The `bundle scaffold-next` command starts a new acquisition from a schema-6 task-count bundle. For a state series or a window study, reuse the saved state or probe definition in a new analysis. For the task-count example above, export the definitions from `first.rccbundle`.

```sh
rcc-refcert bundle scaffold-next first.rccbundle --out next
```

For this reset example, inspect the files in `next/` named `model.json`, `reference.json` and `event.json`. Their definitions and source digests can carry forward. In `next/next_batch_request.json`, supply the new target, tolerance, bit mapping, task IDs and histograms. The new request starts in exploratory mode. To run a prospective study, fix the new event, method, error risks and assignment of tasks before collection. Record the actual sampling design, pairing and analysis timing, then check which calibrations still apply to this acquisition. [Worked second-batch example](REPLAY_RESEARCH_INPUTS.md#test-a-reset-budget-and-reuse-its-definitions)

You can also keep reusable model, reference, and event JSON files in a versioned local directory and pass `--defs-dir <dir>` to `bound counts` alongside the installed `builtin:` seeds. RefCert expands each referenced definition and stores its content and SHA-256 digest in the `.rccbundle`, so updating your local library never alters historical replay ([named definitions and `--defs-dir`](REPLAY_RESEARCH_INPUTS.md#declare-the-measured-event-by-name)).

<a id="test-a-one-reset-explanation-with-your-ai-agent"></a>

## Sample prompt for testing a one-reset explanation

> I want to know whether preparing this target requires more than one paid pure reset. Trace the assumptions of the reset model to our protocol and flag any that the records leave open. Look for a one-reset preparation consistent with our histograms. Show me any circuit you find and a measurement we can make to distinguish its output from the target. Give the probability each state predicts for the same event. Derive the largest probability any one-reset preparation can attain for that event, or prove an upper bound.

Check the proposed model against the apparatus. Verify that each proposed circuit uses only allowed operations and that its predicted probabilities are consistent with the observed joint counts under the sampling model. Check that the proof covers the *entire* one-reset class, then compare the bound with the target prediction before choosing the measurement.
