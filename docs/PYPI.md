# RCC RefCert

[![arXiv: 2509.18205](https://raw.githubusercontent.com/yeruciwenrou-dotcom/rcc-refcert/a3965776a63ec4c49348d1f843f61826d329a3fa/docs/assets/arxiv.svg)](https://arxiv.org/abs/2509.18205)
[![PyPI](https://img.shields.io/pypi/v/rcc-refcert?cacheSeconds=300&label=PyPI)](https://pypi.org/project/rcc-refcert/)
[![Software DOI (all versions)](https://img.shields.io/badge/DOI%20%28all%20versions%29-10.5281%2Fzenodo.22544967-darkgreen)](https://doi.org/10.5281/zenodo.22544967)

**RCC RefCert** is an open-source toolkit for studying quantum circuit complexity.

The toolkit is based on **Reference-Contingent Complexity (RCC)**, introduced by Liu, Tian, and Wu in [*Structure-Fair Quantum Circuit Complexity: An Auditable Information-Theoretic Lower Bound*](https://arxiv.org/abs/2509.18205v4), and [reproduces the paper's reference calculations](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#reference-cases).

RefCert certifies **rigorous lower bounds on optimal quantum circuit complexity** from final-state evidence alone, without solving the global optimization problem.

Start with an exact target spectrum or counts from a prespecified final-state measurement. In a given admissible model, the bound applies to **every circuit that prepares the target within the specified tolerance**.

We used RefCert to probe quantum circuit complexity on two superconducting quantum processors available through [Quafu](https://quafu-sqc.baqis.ac.cn). Our two open datasets cover **[104 qubits on Baihua](https://doi.org/10.5281/zenodo.25215730)** and **[up to 54 qubits on Shenglian](https://doi.org/10.5281/zenodo.25215737)**, with **over 7 million shots** in total. On both devices, we put structural fairness into practice by testing reset budgets directly from noisy final-state counts, without full-state tomography or circuit reconstruction. [See experimental results](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#experiments-on-quantum-processors)

You can also [import and analyze your own measurement data](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#bring-your-own-task-counts-and-reuse-definitions). Worked examples show how to verify bit order on [IBM Vigo](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/FINITE_DATA_STUDIES.md#check-the-mapping-on-a-hardware-file), compare preparations on [IBM Osaka](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#compare-two-preparations-on-ibm-osaka), and decode the public [2015 Delft Bell archive](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#delft-bell-counts) with SHA-256 verification.

---

**[Install & quick start](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#quick-start)** · Run the six-qubit cluster study or verify optimal reset cost in minutes.

[Physical interpretation](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#physical-interpretation) · [Experiments](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#experiments-on-quantum-processors) · [Research&nbsp;tasks](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#research-tasks)\
[Model your experiment](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/AGENT_GUIDE.md) · [Reproduce&nbsp;paper&nbsp;calculations](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#reference-cases) · [New&nbsp;in&nbsp;0.5](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/CHANGELOG.md#050)

- **Make quantum circuit complexity physically comparable.**\
  A circuit can appear to save a reset simply by treating a pure ancilla as a free input. Structural fairness fixes the background reference, allowed operations, and cost rules before the target is chosen. RefCert checks [how much structure each operation can generate](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/MODEL_GUIDE.md#what-a-model-lets-you-study) beyond that reference against its assigned cost. Circuits preparing the same target to the same accuracy then share a common physical cost scale.

- **Certify rigorous complexity lower bounds from final-state evidence.**\
  Without full-state tomography or circuit reconstruction, you can rule out every admissible circuit within a given budget, including those yet to be designed. An exact target spectrum or counts for [a single prespecified event](https://arxiv.org/html/2509.18205v4#S3.SS3) can be enough. RefCert handles sparse joint histograms of up to **1,024 measured bits**.

- **Test circuit budgets under shared readout noise.**\
  Before a reset experiment, RefCert helps you [allocate independent tasks](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#plan-independent-tasks) between target and reference. Because applying the same noisy measurement to target and reference preserves the budget bound, RefCert tests the budget directly on raw counts without inverting a readout matrix and reports how much directional bias the margin can tolerate ([hardware experiments](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#experiments-on-quantum-processors)).

- **Bound potential savings and prove circuit optimality.**\
  Compare the cost of a feasible circuit with the certified lower bound for the same model, target, and tolerance. The difference is an upper bound on how much further optimization can save. In exact diagonal-preserving models, RefCert can [prove the circuit optimal](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#second-run-when-a-lower-bound-proves-optimality-four-qubit-cyclic-reset) when the bounds meet.

- **Use window RCC to bound pure-state preparation and resolve subsystem structure.**\
  Measurements on selected subsystems alone can [bound the cost of preparing an entire pure state](https://arxiv.org/html/2509.18205v4#S5.SS5). While all pure states share zero global von Neumann entropy, their subsystem entropies can differ: [window RCC](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#compare-subsystem-complexity) resolves how complexity is distributed across subsystems for pure and mixed states alike, and separates [local and correlation contributions](https://arxiv.org/html/2509.18205v4#S5.SS4) on the same physical scale for a single state or along a preparation. Complete counts from a projective measurement yield bounds on RCC in the corresponding classical window.

- **Build your own libraries of RCC models and measurement probes.**\
  Store each model's resource assumptions alongside the proof of its reference bound. Once verified, that bound applies to every target in the model. For each probe, record which preparations it can distinguish and which it cannot. You can [reuse the model, reference, and event](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/AGENT_GUIDE.md#reuse-a-model-in-a-new-acquisition) with fresh counts. Package inputs, bias records, and results in a [`.rccbundle` archive](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#reverify-a-shared-analysis) so other researchers can verify your analysis independently. We also optimized the [offline modeling guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/AGENT_GUIDE.md) (`rcc-refcert guide`) for use with your own AI agent.

## Physical interpretation

**Quantum circuit complexity becomes a physical cost only under an explicit physical calibration.** That calibration separates what is absorbed into the background or thermal bath from what enters the generation cost. When low-entropy references, macro-instructions, or program priors introduce directional structure at zero cost, equal circuit lengths can conceal different physical histories.

Consider the product state |0ⁿ⟩ of *n* qubits. Standard circuit models supply it for free as the starting point, whereas generating the same state from a maximally mixed background requires removing *n* bits of entropy, establishing a preferred direction, and applying control, even if a controller encodes a global reset as a single instruction. The state itself is unchanged, yet the shortest admissible generation path compatible with the background has changed.

RCC treats quantum circuit complexity as a **relational physical quantity**. Its postulate of [**structural fairness**](https://arxiv.org/html/2509.18205v4#S2.SS1) requires a consistent choice of reference, allowed operations, control interface, and atomic cost unit before the target is chosen. Purity supplied at the outset belongs in the reference. Generating it during the computation carries a cost. At a given accuracy, the target's complexity is the least cost of preparing it under those conditions.

**The reference sets the zero point. The control interface sets the scale.**\
For an unbiased reference, the target's entropy deficit measures how much structure it carries beyond the background. This deficit is the maximum entropy on the allowed support minus the target's entropy, in bits. The control bandwidth measures how many bits of choice one atomic slot provides. Dividing the deficit by the bandwidth gives the leading term of state-side RCC in [R-structons](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/SCIENTIFIC_SCOPE.md#from-state-information-to-process-cost) (1 st_R = log₂ Γ_R bits for a slot with Γ_R physically distinct actions).

For a general physical reference, such as a thermal Gibbs state, this entropy deficit generalizes to quantum relative entropy against that reference; holding the target fixed while varying the reference temperature changes its structural distance from the background ([compare physical references](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#compare-a-state-series-with-a-physical-reference)).

The [RCC lower-bound theorem](https://arxiv.org/html/2509.18205v4#S3.SS1) gives precise meaning to the idea that **structure cannot arise for free**. A given budget limits how much structure any admissible circuit can generate beyond the reference. Whenever the target requires more structure at the specified accuracy, every circuit within that budget is ruled out. The final state can thus place a **lower bound on the cost of every successful circuit**, even when the preparation history is unknown.

At finite accuracy, the shape of the spectrum matters, not just the mean entropy. In the [three-qubit example](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/examples/isoentropic_spectral_skew.py), both targets have 2 bits of entropy, yet preparing them from a maximally mixed register at trace-distance tolerance 1/20 requires **one pure reset for the first and two for the second**.

The [RCC paper](https://arxiv.org/abs/2509.18205v4) constructs a family of admissible qubit models. At each size, one model can prepare every pure and mixed state of that size to any positive tolerance. The [paired-reset example](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/END_TO_END_EXAMPLE.md) shows a circuit that attains the lower bound in Theorem 3.1.

## Experiments on quantum processors

On [Quafu](https://quafu-sqc.baqis.ac.cn)'s Baihua and Shenglian superconducting quantum processors, we tested whether **structural fairness is physically operational** on noisy many-qubit hardware by auditing **budgets for single-qubit pure resets** directly from final-state target and reference measurements. On Shenglian, we also varied the **reference background** while holding the target data fixed. [Methods and data sources](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md#trace-the-evidence)

### Baihua experiment · 104 qubits

We tested how well 52 stabilizer checks could distinguish a 104-qubit bipartite graph state from the maximally mixed reference despite hardware noise.

When we required all 52 checks to pass, just 3 of 196,608 target shots qualified. Our prespecified noise-tolerant criterion allowed up to 16 failed checks. Applied to the same data, it accepted **97.65% of target shots** and **0.34% of reference shots**.

Treating the 704 primary tasks as independent, we obtained a statistical margin of **+35.505 percentage points** against five resets. A five-reset budget bounds the probability of any event by 2⁵ = 32 times its probability under the uniform reference. Underestimating the reference probability by just 0.1 percentage points would consume [3.2 percentage points of the margin](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md#work-one-budget-back-to-its-physical-meaning). On the same shots, a seven-site event gave a margin of **+20.913 percentage points** against one reset.

### Shenglian experiments · up to 54 qubits

On 54 qubits, we evaluated a seven-site event at a trace-distance tolerance of 0.05. Treating the 128 target tasks and 512 reference tasks as independent, we obtained a statistical margin of **+5.243 percentage points** against one reset.

In a separate four-qubit experiment, we kept the Z-basis histograms of the all-zero and cluster states fixed. With equally weighted reference inputs, the all-zero state had the larger estimated classical KL divergence from the reference. **Changing only the reference weights reversed the ranking**, with the cluster state now higher.

> **[Experimental circuits and measurement protocols](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md)**
>
> For measurement data, circuits and analysis files, see the [Baihua](https://doi.org/10.5281/zenodo.25215730) and [Shenglian](https://doi.org/10.5281/zenodo.25215737) datasets.
>
> Compare [five RCC experimental designs](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md#choose-a-comparison-that-answers-the-question), or follow the [large-circuit protocol](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md#measuring-large-quantum-circuits) covering 104-qubit layout screening, task allocation, five Baihua circuits, and fixed-width Shenglian controls.

## Research tasks

| Research task | What you can do |
|---|---|
| [Model your experiment](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/AGENT_GUIDE.md) | Identify the resources in your protocol, define the cost of each operation, and choose a measurement that distinguishes competing preparations. See the [experimental designs](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md), check the [proof worksheet](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/MODEL_PROOF_OBLIGATION.md), or [verify a finite-control model](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#work-with-your-own-model). Run `rcc-refcert guide` to locate the offline guide. |
| [Test a reset budget with hardware task counts](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#bring-your-own-task-counts-and-reuse-definitions) | Plan target and reference task allocations ([104-qubit protocol](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md#measuring-large-quantum-circuits)), audit sparse joint histograms (up to 1,024 bits) without inverting a readout matrix, inspect the bias budget, and carry definitions into the next batch. |
| [Certify a complexity lower bound from final-state evidence](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#target-spectra-projector-counts-and-finite-sample-windows) | Use an exact target spectrum, fixed-projector or binary-effect counts, or a [complete histogram from a projective measurement](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#finite-sample-windows). The bound applies to every circuit in your model that reaches the target within tolerance. |
| [Prove circuit optimality or bound potential savings](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#second-run-when-a-lower-bound-proves-optimality-four-qubit-cyclic-reset) | Compare the cost of a feasible circuit with the certified lower bound for its target; the gap bounds potential savings, and in exact diagonal-preserving models a match proves optimality. See the cyclic-reset and [cooling](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/FINITE_DATA_STUDIES.md#three-qubit-algorithmic-cooling) studies. |
| [Resolve pure- and mixed-state complexity with window RCC](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#compare-subsystem-complexity) | Compare subsystem complexity profiles for pure or mixed states, separate [local and correlation contributions](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#read-local-and-correlation-contributions), or track them along a [preparation trajectory](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#follow-a-preparation-trajectory). Use complete histograms to bound the difference between two states' RCC readings in the [same measured window](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#finite-sample-windows). |
| [Compare states against thermal and diagonal references](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#compare-a-state-series-with-a-physical-reference) | Evaluate a state series against a Gibbs state or exact diagonal reference, or hold the target fixed while varying the reference temperature or weights. Track relative entropy, max-relative entropy, and signed reference-transformation defects in bits, with low-temperature precision diagnostics ([thermal-field double](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/examples/tfd_thermal_reference.py)). |
| [Share a calculation for independent verification](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#reverify-a-shared-analysis) | Package inputs, protocol definitions, bias records, and results in a [single `.rccbundle`](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/ANALYSIS_BUNDLES.md#export-and-check) so a colleague can recompute and verify the analysis without your original script. |
| [Reproduce the paper's reference calculations](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#reference-cases) | Run `rcc-refcert reproduce --check` and trace each calculation to its equations in the [paper-to-code map](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/PAPER_MAP.md). |

## Quick start

### Install

Use Python 3.10 or newer. In Windows Command Prompt, substitute `python` for `python3` if needed.

**From GitHub or a source archive**, follow [Install from source](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#install-from-source) for the toolkit, notebooks, and example scripts.

**From PyPI**, activate your virtual environment and run the following commands.

```bash
python3 -m pip install "rcc-refcert[plots]==0.5.0"
python3 -m rcc_refcert --version
```

The optional `[plots]` extra enables `--plot` figure exports (SVG, PNG, or PDF for subsystem profiles, cooling trajectories, and reference series; SVG for task-count margins), alongside `--csv` table exports ([export options](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#export-reports-and-plots)). Run `rcc-refcert guide` to print the path to the installed researcher guide, or `rcc-refcert --help` for both the guide and the model proof worksheet.

### First run: why measurement choice matters (six-qubit cluster state)

Compare two measurement strategies at a fixed budget of 20,000 synthetic shots per strategy. The study starts from the maximally mixed reference and targets a six-qubit cluster state with independent phase flips (probability 0.05 per qubit) at trace-distance tolerance 0.05. Run it in a fresh directory.

```bash
rcc-refcert study template cluster > cluster.json
rcc-refcert study analyze cluster.json --bundle cluster.rccbundle
rcc-refcert bundle verify cluster.rccbundle
```

The ideal Z-basis probabilities match the uniform reference. The 20,000 synthetic Z-basis shots yield **0 bits**. Splitting the same shot budget across two alternating local X/Z stabilizer settings (10,000 each) yields **5.33856 bits** and certifies **at least 2 atomic slots** (32 action classes per slot, 5 bits/slot) with at least 99% joint coverage across the binary tests. The **97%** joint coverage in the report includes the full histograms and the Z-basis measurement as well.

A separate [calculation from all 64 eigenvalues](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/FINITE_DATA_STUDIES.md#full-spectrum-comparison) gives a stronger information bound (`5.45437 bits`). The two local settings and the full spectrum certify the same integer lower bound of two slots.

To separate an uninformative basis from a small sample, re-run with 100 shots per setting:

```bash
rcc-refcert study template cluster --shots 100 > small.json
rcc-refcert study analyze small.json
```

The information bound drops to **4.46247 bits** and the cost lower bound drops to **1 slot**, while the ideal Z-basis probabilities still coincide with the reference.

### Second run: when a lower bound proves optimality (four-qubit cyclic reset)

To see a lower bound meet a feasible preparation in an exact diagonal-preserving model, run the four-qubit cyclic-reset task:

```bash
rcc-refcert cost template cyclic-reset > task.json
rcc-refcert cost analyze task.json --bundle task.rccbundle
rcc-refcert bundle verify task.rccbundle
```

At trace-distance tolerance `1/10`, the certified interval for optimal preparation cost is **[5, 5] atomic slots**, including halt. A verified five-slot program reaches the target and every lower-cost program is excluded.

Changing `epsilon_values` in `task.json` to `["1/10", "11/25", "9/20"]` scans three tolerances and returns `[5, 5]`, `[4, 5]`, and `[4, 4]`. At `11/25`, the general bound leaves room to save at most one slot. A four-slot program must spend one slot on halt. At least [one qubit remains maximally mixed](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#why-five-slots-are-necessary), so the trace distance is at least `9/20` and five slots are still necessary.

### Install from source

Start in the repository root. If you downloaded the [0.5.0 source archive](https://github.com/yeruciwenrou-dotcom/rcc-refcert/archive/refs/tags/v0.5.0.zip) or `rcc_refcert-0.5.0.tar.gz`, extract it and open its top-level directory. To install into an active environment, run `python3 -m pip install .`. To create a fresh environment and reproduce the reference calculations, run these commands.

```bash
python3 --version
python3 quickstart.py --reproduce-only
```

The script creates `.venv`, installs the locked verification dependencies, checks the frozen reference evidence, and writes fresh outputs to `generated_results/`. Expect three `MATCH` checks. Run `python3 quickstart.py` to include the test suite.

If you ran `quickstart.py`, activate its environment before the [first run](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#first-run-why-measurement-choice-matters-six-qubit-cluster-state) with `source .venv/bin/activate` on macOS/Linux or `.venv\Scripts\activate.bat` in Windows Command Prompt.

The source examples below use `.venv/bin/python` on macOS/Linux or `.venv\Scripts\python.exe` on Windows (join lines and omit trailing `\` on Windows). If you installed into an existing environment, use its Python interpreter in place of these paths. The [archived 0.4.0 source](https://github.com/yeruciwenrou-dotcom/rcc-refcert/archive/refs/tags/v0.4.0.zip) remains available for reproducing that earlier release.

## Research workflows

### Bring your own task counts and reuse definitions

When an instrument returns a joint histogram per hardware task, run the built-in two-qubit reset example from an empty directory to see how task-level uncertainty shapes the verdict:

```bash
rcc-refcert bound template task-counts > batch1.json
rcc-refcert bound counts batch1.json --bundle first.rccbundle
rcc-refcert bundle verify first.rccbundle
```

This synthetic example tests one pure reset per branch at trace-distance tolerance 0.05. The observed task means give a raw margin of **+29.375 percentage points**. With just two tasks per arm, the task-level bounds bring the margin `L − ε − 2 U` down to **−152.605 percentage points**, leaving the one-reset budget open. The factor of two doubles the contribution of uncertainty in the reference response.

To analyze your own batch, follow the [CSV format and import instructions](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/AGENT_GUIDE.md#test-a-budget-with-task-counts). Before collecting new data, generate a planning request with `rcc-refcert bound template plan-tasks > task-plan.json`, adapt it to your experiment and run `rcc-refcert bound plan-tasks task-plan.json` to allocate tasks between target and reference. For a follow-up batch, run `rcc-refcert bundle scaffold-next first.rccbundle --out next` to [carry over the model, reference, and event definitions](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#test-a-reset-budget-and-reuse-its-definitions) while clearing previous acquisition records so new counts, bit mapping, and physical bias records are checked fresh.

To design a distinguishing measurement from scratch, start with a concrete test case: [can a Z-basis histogram distinguish a Bell state from a one-reset mixture?](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/AGENT_GUIDE.md#can-the-z-histogram-distinguish-these-two-preparations)

### Work with your own model

Keep your apparatus models and measurement probes in two libraries. The model records the resource assumptions, reference bound, and proof. Each probe records the states it distinguishes, the joint outcomes it needs, and its blind spots. Reuse the verified reference bound while the resource assumptions hold. For each new acquisition, check the measurement basis, labels, and decoding. A probe that needs a different basis can suggest the next measurement.

Use the [offline modeling guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/AGENT_GUIDE.md) (`rcc-refcert guide`) and the [model proof worksheet](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/MODEL_PROOF_OBLIGATION.md) (`rcc-refcert bound template model-proof`) to formalize the preparation model and check whether any low-cost circuit could reproduce your histograms, then choose a measurement that distinguishes their outputs from the target.

For a custom finite-control model, describe its channels, physical reference, control language, and cost rules once, then verify the reference certificate and bundle it with target-state tasks so another researcher can reverify the result without the original script.

After the [source installation](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#install-from-source), run:

```bash
.venv/bin/python examples/custom_model_workflow.py --bundle alternating.rccbundle
.venv/bin/python examples/cyclic_reset_workflow.py --bundle cyclic-reset.rccbundle
```

The first prepares a **Bellman–Choi certificate (H.3)** on an alternating qubit model where independent verification passes even though the local gain–cost sufficient test fails. The second uses a **reference-potential certificate (H.4)** for a four-qubit register and bounds preparation cost from both an exact spectrum and synthetic counts (**at least 2 atomic slots**). The [five-slot optimum](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#second-run-when-a-lower-bound-proves-optimality-four-qubit-cyclic-reset) uses an additional argument about the allowed programs. See the [custom-model guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/CUSTOM_MODELS.md) and [verify a model's reference bound](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/CUSTOM_MODELS.md#prepare-and-verify-a-candidate).

### Target spectra, projector counts, and finite-sample windows

Compute, record, and replay a bound directly from an exact target spectrum (the four-dimensional template certifies at least **1 atomic slot** and decomposes mean relative information, spectral skew, and smoothing loss in bits alongside the `st_R` readout):

```bash
python3 -m rcc_refcert bound template spectrum > spectrum.json
python3 -m rcc_refcert bound spectrum spectrum.json
python3 -m rcc_refcert bound spectrum spectrum.json --format json > bound.json
python3 -m rcc_refcert bound replay bound.json
```

In Windows PowerShell 5.1, use `python -m rcc_refcert bound template spectrum | Out-File spectrum.json -Encoding ascii`. To test synthetic fixed-projector counts (550 hits in 1,000 trials), run `python3 -m rcc_refcert bound template counts > counts.json` followed by `python3 -m rcc_refcert bound counts counts.json`.

For real experiments, fix the protocol before data collection with `bound prepare-protocol` and keep its digest with the dataset. See the [terminal-state guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/TERMINAL_BOUNDS.md), [fixed-projector counts](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/TERMINAL_BOUNDS.md#fixed-projector-counts), [sample-size planning](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/TERMINAL_BOUNDS.md#plan-a-fixed-sample-size), and [target and reference counts](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/TERMINAL_BOUNDS.md#target-and-reference-counts-for-the-same-effect) (where 550 target hits and 250 reference hits in 1,000 shots each certify at least one slot at 95% joint coverage).

A complete histogram from a projective measurement can also certify a cost lower bound. The [`pvm-counts` example](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#finite-sample-windows) certifies at least **1 atomic slot** in the supplied eight-action model.

To compare two states, measure both in the same window. With 20,000 synthetic Bell-basis shots each, a Bell pair exceeds a reduced GHZ pair by at least `0.37086784 st_R` in that classical window at 99% joint coverage, while the containing quantum window leaves their ordering open. [Finite-sample windows](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#finite-sample-windows)

### Finite-data studies: IBM Vigo and three-qubit cooling

To check the bit order of 1,024 shots from the five-qubit [IBM Vigo processor](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/FINITE_DATA_STUDIES.md#check-the-mapping-on-a-hardware-file), run `rcc-refcert study import-counts --example ibm-vigo`. The example maps the original pyGSTi qubit labels to Qiskit register positions while preserving the recorded bit strings.

To verify the [three-qubit cooling optimum](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/FINITE_DATA_STUDIES.md#three-qubit-algorithmic-cooling), generate the input and then analyze it.

```bash
rcc-refcert study template cooling > cooling-study.json
rcc-refcert study analyze cooling-study.json
```

At trace-distance tolerance `1/50`, the eight-slot program can be shortened to six slots. The lower bound rules out every shorter program. [Numerical candidate diagnostics](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#numerical-models-and-candidate-diagnostics)

### Resolve pure- and mixed-state complexity with window RCC

All pure states of a register have zero entropy. At a fixed uniform reference and control bandwidth g_R = log₂ Γ_R, they therefore share the same global RCC leading term. Subsystem windows reveal how the structure is distributed. For a uniform product reference, the window RCC reading is `C_{R,A} = [log₂ d_A − S(ρ_A)] / g_R` in R-structons (st_R). Across a bipartition, the global reading splits into the two local readings plus the correlation contribution.

```bash
python3 -m rcc_refcert probe export w1-quantum-organization > windows.json
python3 -m rcc_refcert window analyze windows.json --bundle windows.rccbundle
```

At 2 bits per R-structon, two Bell pairs and a four-qubit GHZ state both read `2 st_R` globally. A two-qubit window reads `1 st_R` for a Bell pair and `0 st_R` for qubits from different pairs. In the GHZ state, every two-qubit window reads `0.5 st_R`.

Use `rcc-refcert probe list` and `rcc-refcert probe show w1-quantum-organization` to inspect the built-in catalog (W1 through W3) and extend it into your own archived library of reusable window probes across future targets and noise models.

To compare a state series against a Gibbs state or custom exact diagonal reference in bits with low-temperature precision diagnostics, see the [physical-reference state-series guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#compare-a-state-series-with-a-physical-reference) and [thermal-field-double example](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/examples/tfd_thermal_reference.py). See also the [window guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#subsystem-complexity-profiles), [supply your own density matrix](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#your-own-matrix-and-tensor-labels), and the [workflow notebook](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/RCC_Workflows_Quickstart.ipynb).

### Reverify a shared analysis

Replace `cyclic-reset.rccbundle` with the file you received. To try the example below, first [run the cyclic-reset script](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#work-with-your-own-model). The [quick start](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#second-run-when-a-lower-bound-proves-optimality-four-qubit-cyclic-reset) produces `task.rccbundle`, which contains the cost analysis for the same target.

```bash
python3 -m rcc_refcert bundle inspect cyclic-reset.rccbundle
python3 -m rcc_refcert bundle verify cyclic-reset.rccbundle \
  --output cyclic-reset-verification.json
```

`inspect` checks internal consistency. `verify` recomputes the analysis from its archived inputs and compares the fresh result against the original record. For certificate bundles, read **Fresh matrix verification** and **Historical results supported** together. See the [analysis-bundle guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/ANALYSIS_BUNDLES.md).

## Notebooks and Python API

### Jupyter notebook

After the [source installation](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/README.md#install-from-source), install the optional notebook dependencies and register the kernel:

```bash
.venv/bin/python -m pip install -e ".[notebook]"
.venv/bin/python -m ipykernel install --user \
  --name rcc-refcert --display-name "Python (rcc-refcert)"
.venv/bin/python -m jupyterlab
```

| Tutorial | What you will do |
|---|---|
| [Models and certificates](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/RCC_Quickstart.ipynb) | Analyze finite-control models, verify reference certificates, and reproduce paper calculations. |
| [Terminal-state bounds](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/RCC_Bounds_Quickstart.ipynb) | Calculate bounds from exact spectra or fixed-projector counts, then save and replay the record. |
| [Preparation costs and complexity profiles](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/RCC_Workflows_Quickstart.ipynb) | Compare preparation costs, map window RCC across subsystems and cooling trajectories, and share evidence bundles. |

Select **Python (rcc-refcert)** as the kernel. These dependencies are optional and do not enter the runtime package.

### Python API

Audit a bundled reference model directly:

```python
from rcc_refcert import audit_case, get_case

result = audit_case(get_case("multiblock-rectangular"))
print(result.matches_expectations)
print(result.model_analysis.fixed_model_domination.constant)
print(result.gain_cost.outcome.value)
```

This prints `True`, `15/14` numerically, and `fail` for the intentionally failed local gain–cost test while both matrix certificates pass. Key entry points include `Action` and `FiniteControlModel` ([model guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/MODEL_GUIDE.md)), `bound_from_spectrum`, `plan_counts`, `prepare_effect_protocol`, and `bound_from_counts` ([replay guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/TERMINAL_BOUNDS.md#records-zero-results-and-replay)), `analyze_windows` and `analyze_pvm_windows` in `rcc_refcert.workflows`, and `analyze_cost`, `compare_cost_results`, and `compose_interval` ([workflow sharing](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/COST_AND_WINDOWS.md#share-and-reverify-a-workflow)).

## Paper reference cases and scientific scope

> **Manuscript alignment.** This source tree is aligned with version 4 of the
> [RCC manuscript](https://arxiv.org/abs/2509.18205)
> ([fixed V4](https://arxiv.org/abs/2509.18205v4)). Appendix labels and
> equation numbers refer to manuscript version 4.

### Reference cases

| Case | Scientific role | Intended result |
|---|---|---|
| `dephase-or-halt` | Transparent closed-form realization | Every supplied route passes |
| `multiblock-rectangular` | Direct-sum, rectangular-Kraus, and certificate diagnostic | Realization, fixed-point, and reference-certificate checks pass; original codewords fail the local gain–cost test while the suggested prefix code meets it |
| `dark-nonhalting` | Least-fixed-point boundary with a recurrent nonhalting sector | Process remains valid; linear-inverse method is unavailable and leaves the minimum domination constant unevaluated |

Reproduce the paper's frozen reference calculations in any installed environment:

```bash
python3 -m rcc_refcert reproduce --check
```

Expect three `MATCH` checks (expectations, data, and report). See the [paper-to-code map](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/PAPER_MAP.md) for the exact definitions and equations.

### Results and scientific scope

RCC is a structure-fair, model-relative framework for defining and
lower-bounding quantum circuit complexity. Exact diagonal models give rigorous cost intervals by combining a lower bound with a feasible program. For numerical matrix inputs, RefCert reports each candidate's cost and distance from the target.

Finite-control matrix and certificate checks report `pass`, `fail`, `inconclusive`, or `not_applicable` with an explicit evidence level (currently `numerical`). Terminal-state records separate scalar enclosure, numerical certificate evidence, and sampling confidence.

Explicit matrix and path algorithms target small finite models. They check resource budgets before dense construction and flag unresolved numerical precision.

Event- and task-level bounds operate directly on sparse joint histograms of up to 1,024 measured bits without constructing exponential state spaces ([numerical limits](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/MODEL_GUIDE.md#numerical-and-resource-limits), [output contract](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/OUTPUT_CONTRACT.md), [scientific scope](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/SCIENTIFIC_SCOPE.md)).

## Further reading

- [Design circuits and measurements](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/EXPERIMENTAL_METHODS.md) to test a budget and set calibration targets.
- [Model proof worksheet](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/MODEL_PROOF_OBLIGATION.md): record a model's resource assumptions and bound argument.
- [Scientific scope](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/SCIENTIFIC_SCOPE.md) · [Paper-to-code map](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/PAPER_MAP.md) · [Conventions](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/CONVENTIONS.md) · [Output contract](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/OUTPUT_CONTRACT.md)
- [Section VII.B of the paper](https://arxiv.org/pdf/2509.18205v4#page=27) discusses how RCC relates to holographic CV and CA complexity proposals.
- [Version 0.5.0 release](https://github.com/yeruciwenrou-dotcom/rcc-refcert/releases/tag/v0.5.0) · [Full release notes for 0.5](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/CHANGELOG.md#050) · [Release history](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/CHANGELOG.md) · [Version 0.4.0 release](https://github.com/yeruciwenrou-dotcom/rcc-refcert/releases/tag/v0.4.0) and [citation for the archived examples](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.4.0/README.md#citation-and-license).

### Contributing

Propose a new model, design a measurement or independently reproduce a result. See the [research directions and contribution guide](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/CONTRIBUTING.md), [local verification](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/CONTRIBUTING.md#local-verification) and [GitHub Issues](https://github.com/yeruciwenrou-dotcom/rcc-refcert/issues).

### Repository structure

| Path | Contents |
|---|---|
| `src/rcc_refcert/` | Model, certificate, bound, cost, window, and `study` APIs, CLI, and evidence bundle formats |
| `src/rcc_refcert/workflows/data/` | Packaged study resources, including IBM Vigo counts, qubit layout, and attribution |
| `examples/` | Custom-model, cyclic-reset, numerical-cost, paired-reset, six-spin QuTiP quench, equal-entropy, thermal-field-double, IBM Osaka, [Delft Bell reader](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/REPLAY_RESEARCH_INPUTS.md#delft-bell-counts), diagonal-action, and `half_erasure.json` workflows |
| `RCC*Quickstart.ipynb` | Executable model, bound, cost, and window tutorials |
| `results/` | Frozen reference report and structured data (`generated_results/` holds local quickstart output) |
| `docs/`, `tests/` | Guides, contracts, and scientific/interface regressions |

## Citation and license

Please cite both the version of RCC RefCert you used and the RCC paper.

**Software**

HongZheng Liu, YiNuo Tian, Zhiyue Wu, and Jianqun Cheng. *RCC RefCert: A Research Toolkit for Structure-Fair Quantum Circuit Complexity*. Version 0.5.0 (2026). [DOI 10.5281/zenodo.25217309](https://doi.org/10.5281/zenodo.25217309) · [Software citation (CITATION.cff)](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/CITATION.cff)

For reproducibility, [record the full source commit](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/docs/ANALYSIS_BUNDLES.md#record-the-software-revision). Run `rcc-refcert --version` for an installed distribution. For an unstamped checkout, also record `git rev-parse HEAD`.

**Research paper**

HongZheng Liu, YiNuo Tian, and Zhiyue Wu. *Structure-Fair Quantum Circuit Complexity: An Auditable Information-Theoretic Lower Bound*. [arXiv:2509.18205v4](https://arxiv.org/abs/2509.18205v4).

**License**

The source code is available under the [MIT License](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/LICENSE). The IBM Vigo and Osaka example counts are distributed under CC BY 4.0 ([data attribution](https://github.com/yeruciwenrou-dotcom/rcc-refcert/blob/v0.5.0/NOTICE.md)).

**Acknowledgments**

We thank the Beijing Academy of Quantum Information Sciences (BAQIS) for making the Baihua and Shenglian superconducting quantum processors available to the public through the [Quafu](https://quafu-sqc.baqis.ac.cn) cloud platform.

We also acknowledge OpenAI's GPT and Google's Gemini for assistance with software engineering, documentation, and independent cross-checking. The authors take full responsibility for the software and its results.
