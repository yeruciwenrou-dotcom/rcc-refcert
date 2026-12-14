# Contributing to RCC RefCert

How close is a circuit to optimal? A shorter preparation or a stronger lower bound can close the gap. A new measurement can reveal correlations that earlier tests missed.

We welcome new models, proofs, experiments and independent reproductions.

[**Propose a study**](https://github.com/yeruciwenrou-dotcom/rcc-refcert/issues/new?template=scientific-proposal.yml) · [**Report a bug**](https://github.com/yeruciwenrou-dotcom/rcc-refcert/issues/new?template=bug-report.yml) · [**Improve the documentation**](https://github.com/yeruciwenrou-dotcom/rcc-refcert/issues/new?template=documentation.yml) · [**Local verification**](#local-verification) · [**Pull requests**](#submitting-a-pull-request)

## Research directions

**Physical models and reference states**\
Which resources does an apparatus supply before a circuit runs? Vary the reference, control language or resource assignment and show how the cost changes for a fixed target. [Build a model](docs/MODEL_GUIDE.md#a-complete-two-action-model)

**Lower bounds and optimal circuits**\
In the [four-qubit cyclic reset](docs/COST_AND_WINDOWS.md#why-five-slots-are-necessary), one untouched qubit closes a gap left by the general lower bound. Can you turn this argument into a reusable certificate for a wider class of reset models? Show where it sharpens the bound and where it stops working.

**Experiments and measurements**\
We tested two reset budgets with the same shots on 104 qubits of the Baihua superconducting processor. How well does the same measurement work on another processor? Adapt the [104-qubit protocol](docs/EXPERIMENTAL_METHODS.md#measuring-large-quantum-circuits) to a new layout and report how the target and reference pass rates change. You can also [design an experiment](docs/EXPERIMENTAL_METHODS.md#choose-a-comparison-that-answers-the-question) to distinguish competing preparations or compare readout settings.

**Subsystems and dynamics**\
Where does complexity accumulate during cooling or a quench? Compare [local and correlation contributions](docs/COST_AND_WINDOWS.md#read-local-and-correlation-contributions) along a trajectory, or design a probe that distinguishes states with the same global reading.

**Algorithms and numerical verification**\
Try an alternative solver, improve a numerical enclosure or identify a difficult precision regime. Include a case with a known answer and compare accuracy, runtime or memory use. [Numerical methods and limits](docs/MODEL_GUIDE.md#numerical-and-resource-limits)

**Independent reproduction**\
Recompute a [reference case](README.md#reference-cases), verify a [shared analysis](docs/ANALYSIS_BUNDLES.md) or connect a derivation to executable code in the [paper map](docs/PAPER_MAP.md). A clearer example or notebook is a contribution in its own right.

## How to contribute

For a substantial research extension, open a **Scientific proposal** with the physical question, the construction and a result another researcher could check. A worked example helps others assess the idea.

For a **Bug report**, give the smallest input that reproduces the problem, the expected and observed results, the package version and your environment. For a **Documentation improvement**, link the passage and describe what the reader needs to understand or do.

<a id="scientific-contract"></a>

## Scientific standards

Identify which claim your evidence supports, from a single input or fixed model to a family of models or the theorem itself. For a family, identify the constants that hold across sizes and justify the physical and transcription assumptions uniformly. See [scientific scope](docs/SCIENTIFIC_SCOPE.md) and [mathematical conventions](docs/CONVENTIONS.md).

Pair a positive example with a boundary case that catches the most plausible error. For example, a reversed tensor order can pass a symmetric test. Choose a case where the order changes the answer.

### Adding a model or certificate

Record the reference, resource supply, free and paid operations, cost unit and bound proof in the [model worksheet](docs/MODEL_PROOF_OBLIGATION.md), and declare controls, actions, codewords and expected results for finite-control models ([model guide](docs/MODEL_GUIDE.md)). For convention changes, show the effect on the relevant formula and add a focused test.

Verify the supplied proof on the actual model and use the returned upper constant. Distinguish a candidate value from a verified bound. If the gain–cost test fails, a Bellman–Choi or reference-potential certificate may still succeed. Changing codewords changes the model. Include near-critical and nonhalting cases where relevant.

### Changing terminal-state calculations

Describe the bound, the measurement assumptions and the [conversion to preparation cost](docs/TERMINAL_BOUNDS.md). Preserve exact inputs and conservative rounding through calculation, serialization and replay. Test the bound against a known answer, including a zero or boundary case. For integer-slot bounds, establish integer costs. For an upper bound on optimal cost, supply a program that reaches the target within tolerance.

For counts, check both arms' state and dataset identities, event definitions, wire order, sample sizes, risk allocations and acquisition records. Test joint coverage when witnesses share an event. Document the sampling and readout assumptions of any new method.

### Adding a research probe

Start from an [exported probe](docs/COST_AND_WINDOWS.md#state-windows-and-probes). Specify its question, inputs, labels, reference scale and editable parameters. Give one comparison it resolves and one it cannot distinguish. Check the result independently, then save and reverify it. Give the probe a new revision when a parameter changes meaning.

### Changing analysis bundles

Preserve the inputs, protocol, event identity, component digests and historical result. Report fresh calculations separately. Update templates, validators, replay and the [output contract](docs/OUTPUT_CONTRACT.md) together. Test transfers for every affected [bundle schema](docs/ANALYSIS_BUNDLES.md) (including H.3 and H.4 certificates in schema 1 and dual-view replay or next-batch scaffolding where applicable), along with invalid inputs and resource limits.

## Local verification

From the repository root, run `python3 quickstart.py --reproduce-only` to create `.venv` and install the package with its development dependencies. With an existing environment, use `python -m pip install -e ".[dev]"` instead.

Activate the environment with `source .venv/bin/activate` on macOS or Linux, or `.venv\Scripts\activate.bat` in Windows Command Prompt. Run the checks from the repository root.

```bash
python -m ruff check .
python -m ruff format --check .
python -W error -m pytest
python -m rcc_refcert reproduce --check results/reference_report.md
```

When editing the README, run `python tools/render_pypi.py` to refresh the [package description](docs/PYPI.md). Check the rendered links, formulas and examples.

### Checking the distributions

Commit the changes before running `python -m build` so both distributions record the source revision. Install the wheel and the source distribution in separate, fresh environments. From outside the checkout, run each of these scripts by absolute path with the installed environment's Python.

| Script under `tests/` | What it checks |
|---|---|
| `distribution_smoke.py` | Installed examples, packaged evidence, attribution and replay |
| `bundle_smoke.py` | H.3 and H.4 certificate transfers and protocol identity |
| `workflow_smoke.py` | Preparation costs, windows, probes and independent verification |

CI also executes the three notebooks and checks the public entry points on macOS and Windows.

## Submitting a pull request

Explain what changes for the researcher and include the input or command that demonstrates it. Link the relevant equation or guide and report the checks you ran. For a documentation correction, link the passage and show the correction.

For changes to scientific output, report the value, unit and model or acquisition conditions. For an unresolved result, name the missing datum or criterion. Check how both outcomes read, including an archived example for replay changes. When the expected results change, explain why and regenerate the reference data and report from the same verified run.
