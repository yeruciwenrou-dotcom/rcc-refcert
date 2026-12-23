# Designing circuits and measurements for RCC

This guide explains how to design quantum circuits and measurements that test
RCC preparation budgets on real hardware, drawing on our experiments with
**104 qubits on Baihua** and **up to 54 qubits on Shenglian** through
[Quafu](https://quafu-sqc.baqis.ac.cn). It covers
[five experimental comparisons](#choose-a-comparison-that-answers-the-question),
a [worked five-reset budget and calibration requirement](#work-one-budget-back-to-its-physical-meaning),
[protocols for measuring large circuits](#measuring-large-quantum-circuits), a
[four-step checklist for other devices](#reuse-a-design-on-a-different-device),
and [where to trace the archived data](#trace-the-evidence).

Before taking data, choose an event whose predicted target probability
exceeds the bound for every preparation within the budget. Allow for
preparation tolerance and measurement uncertainty.

A low-cost circuit that reproduces your histogram reveals a blind spot.
Choose a measurement that distinguishes it from the target. Then test
whether the combined evidence rules out **every preparation within the
budget**, as in the [Bell parity example](AGENT_GUIDE.md#can-the-z-histogram-distinguish-these-two-preparations).

## Choose a comparison that answers the question

| Question | Circuit or measurement design | What the comparison resolves |
| --- | --- | --- |
| Can a single event distinguish preparations with equal designed entropy? | Couple three system qubits to three environment qubits. Give the reduced system a flat or a skewed spectrum, each with entropy 1 bit. Test the same two leaf stabilizers jointly. | The joint pass rates on Shenglian were 55.42% and 79.39%. The entropy equality holds for the ideal designs. Comparing entropies on the device requires state estimates and an equivalence tolerance. |
| Which correlations cross a chosen cut? | Use four CZ gates in each of two six-site circuits. Keep a bridge across the cut in one circuit and redistribute the gates in the other. Single-qubit operations also differ. Measure the same sites in the same bases. | The measured classical mutual information between `c1` and `c2 XOR c4` was 0.29365 bit in the circuit with the bridge and 0.00019 bit in the other circuit. |
| Can a fixed local event still test a budget as the preparation grows? | Keep three checks on the same seven physical sites in 24-, 44- and 54-qubit preparations. Compare the full 54-qubit circuit with a cropped preparation at the same readout width. | The event tests the same one-reset budget at each width. The crop and the full 54-qubit arm share all 512 reference tasks. Account for that dependence when comparing their margins. |
| How does the reference affect the result? | Keep the target histograms fixed and reweight the measured responses to computational inputs. In a separate control, keep the input, terminal mask and time block fixed while varying the CZ history. | Reweighting measures sensitivity to the chosen background. The matched pairs test sensitivity to the actual gate sequence under the acquisition conditions. |
| How much of a graph preparation can one readout resolve? | For a bipartite graph, measure X on one color and Z on the other. Check each X outcome against the parity of its neighbors. Score a graph-wide threshold and a local conjunction on the same shots. | One acquisition supplies both events. Their sampling errors can be correlated. Exchanging X and Z probes the other color on fresh preparations. |

The Shenglian experiments include the equal-entropy, bridge, fixed-window and
reference comparisons. The Baihua graph experiment used 104 sites, 83 CZ
gates in three layers and 52 checks per color. Target and main reference
circuits shared the CZ layers. A separate set of paired reference circuits
tested the effect of including those layers.

## Work one budget back to its physical meaning

The Baihua target passed the registered event when at most 16 of the 52
A-color checks failed. Each reference task started with an independently sampled
computational-basis string. Both arms used the same logical readout and scoring rule.

| Arm | Tasks | Hits / shots | One-sided probability bound |
| --- | ---: | ---: | ---: |
| Target | 192 | 191,990 / 196,608 | Lower endpoint $L_T = 0.94197405$ |
| Reference | 512 | 1,794 / 524,288 | Upper endpoint $U_R = 0.01677894$ |

Each task contributes one bounded fraction. The prespecified analysis
treats the tasks as independent and assigns risk 0.001 to each endpoint,
giving at least 99.8% joint coverage for this pair. The displayed endpoints
are rounded. The calculation below uses their full precision.

Start with a maximally mixed register of fixed size. Free operations preserve
that state, every pure auxiliary is accounted for, and all trials contribute
to the output. Writing the uniform reference as $\sigma$, a paid single-qubit
pure reset maps $\sigma$ to an operator bounded above by $2\sigma$.
Positivity propagates the bound. With at most $k$ resets on every branch,
the unconditional output obeys $\rho\leq 2^k\sigma$ in this model.
Any common terminal event therefore has probability at most $2^k$ times
its reference probability. Trace-distance tolerance
$\epsilon$ leaves the statistical margin

$$M_k=L_T-\epsilon-2^k U_R.$$

For five resets at $\epsilon=0.05$, the margin is $M_5=0.35504783$.
To exclude that budget, establish a common effective measurement and
independently bound how much the target response could be overstated
($d_T$) and the reference response understated ($d_R$). They must satisfy

$$
d_T + 32d_R \lt M_5.
$$

**What precision should the next calibration reach?** Each additional
0.1 percentage point of reference bias consumes 3.2 percentage points of
margin. Even with $d_T=0$, the reference bias bound must lie below
$M_5/32$, about 1.1095 percentage points. This is a requirement on the
calibration. If the conditions hold, every successful preparation has at
least one branch using six or more resets.

More independent reference tasks can sharpen $U_R$. A systematic mismatch
in the measurement or reference preparation calls for a direct calibration.
The sampling unit matters too. Repeating the calculation with the 16
acquisition blocks as the independent units leaves the five-reset budget
open. Preserve the acquisition order so others can test this sensitivity.

## Measuring large quantum circuits

**A strong signal across the register can hide a poor choice of window.**
On Baihua's first 104-qubit layout, at least 923 of 1,024 shots in each
of four target pilots met the full-register threshold. Yet two sites
in the seven-site window, Q125 and Q127, returned a prepared 1 only
46% and 58% of the time in the address tests. We kept the width and
changed the layout.

### Test the layout under simultaneous readout

Give each site a distinct seven-bit label. For each bit position,
prepare the corresponding pattern of zeros and ones across all 104 sites
and its complement. Measure in Z. Recover each label from the signs of
the seven differences in the frequency of reading 1. Check the recovered
order against the compiled measurement map. Score the assignments of 0
and 1 separately.

In a pilot with no CZ gates, we prepared Q125 in state 1. We applied
`ry(-pi/2)` to Q126 and Q138, each initially in state 0. Under ideal
Z readout each neighbor then yields 0 and 1 with equal probability.
We grouped Q125 outcomes by the two neighboring readings in the
**same shot**.

| Q126 and Q138 | 00 | 01 | 10 | 11 |
| --- | ---: | ---: | ---: | ---: |
| Q125 read as 1 | 259/282 | 162/248 | 63/258 | 46/236 |
| Conditional frequency | 91.8% | 65.3% | 24.4% | 19.5% |

We moved the window, rebuilt the checks from the new edges and tested
the revised layout on fresh pilots. The number of sites reaching 80%
correct assignment in both directions rose from 94 to 101. To isolate a
neighbor's influence, vary its **preparation** in interleaved trials
with the readout map fixed.

### Choose a threshold that preserves contrast

The target circuit applied a Hadamard to each qubit, then 83 CZ gates
in three layers across 22 connected components. The reference circuits
applied the same CZ layers to uniformly sampled computational basis
states. Both arms measured X on color A and Z on color B.

Count a failure when an A outcome disagrees with the parity of its
neighbors. On the ideal uniform reference, fixing all B outcomes leaves
52 independent, fair A bits. Each check uses a different A center, so
the failure count follows a binomial distribution with parameters 52
and 1/2.

| Event on the same 104-bit shots | Target hits / 196,608 | Reference hits / 524,288 |
| --- | ---: | ---: |
| All 52 checks pass | 3 | 0 |
| At most 16 checks fail | 191,990 | 1,794 |
| All three window checks pass | 107,359 | 63,805 |

**How many failures can the test tolerate?** For a five-reset budget
the relevant contrast is $p_T-32p_R$. Admitting one extra percentage
point of reference shots must recover more than 32 points of target
acceptance to improve it. Use pilot data to compare thresholds, then
fix one for the main run. At the registered threshold of 16 the ideal
reference tail is 0.3894%. We measured 0.3422%.

A common noisy readout changes the effective event in both arms.
The [budget bound](#work-one-budget-back-to-its-physical-meaning)
holds for every such event. This lets us compare the measured counts
directly without inverting a readout matrix.

### Plan the number of independent reference tasks

Why run more reference tasks than target tasks? Even with **zero hits**
in 192 independent reference tasks, the geometric upper endpoint at
one-sided risk 0.001 is $1-0.001^{1/192}$, or 3.53%. Multiplying by 32
already exceeds 100%. Taking more shots within those tasks leaves
that floor unchanged.

We used 512 independent reference draws and 192 target tasks. Across
16 time blocks we also ran 32 pairs with and without CZ gates, 16
complementary readouts with X and Z exchanged, and four address checks.
Each pair held the input and terminal mask fixed to isolate sensitivity
to the CZ sequence. Compare the two rates within each pair and preserve
the order of acquisition to check for drift.

<details>
<summary>Compare three allocations of 704 tasks</summary>

This planning calculation holds each arm's response constant at its
observed mean. Change the rates to your pilot estimates. The
[task planner](REPLAY_RESEARCH_INPUTS.md#plan-independent-tasks)
finds allocations with positive margin.

```python
target, reference = 191990 / 196608, 1794 / 524288
for n_target in (192, 352, 512):
    n_reference = 704 - n_target
    lower = target * 0.001 ** (1 / n_target)
    upper = 1 - (1 - reference) * 0.001 ** (1 / n_reference)
    margin = lower - 0.05 - 32 * upper
    print(n_target, n_reference, f"{100 * margin:+.2f}")
```

The projected margins are +35.51, +17.83 and −32.30 percentage points.
At fixed arm means, variation between tasks reduces the geometric mean
of target pass rates or reference non-hit rates (`1 - reference`). The constant-rate
calculation therefore gives the largest margin for each allocation.
Using the observed task fractions gives **+35.505 percentage points**
for the 192/512 allocation. To test sensitivity to drift, we repeated
the calculation with 16 time blocks as the sampling units in both arms.
The five-reset margin then turned negative.

</details>

### Score two events from one readout

On each main task we randomized the signs of the terminal rotations
about the Y axis on the 52 A sites without adding a gate layer. Undo
each task's XOR mask in classical register order before pooling. Score each distinct
corrected word once and weight it by its count. For a fixed graph the
work scales with the number of observed words.

The check at Q2 compares its X outcome with the parity of the Z
outcomes at Q3 and Q15. The checks at Q14 and Q16 also use Q15.
Test all three together on each shot. Multiplying their separate pass
rates would discard the correlations that the seven-site window probes.

<details>
<summary>Open five submitted circuits and replay two tasks with RefCert</summary>

Run this Python example from the extracted **[Baihua complete edition](https://doi.org/10.5281/zenodo.25215730)**
with RefCert installed. Use `python3 -B` to keep the dataset directory
unchanged. Its `SourceRecords` checks the file digests and retrieves the
submitted and transpiled OpenQASM. The records below cover the Q125
pilot, one target, one reference and a matched pair with and without CZ.

```python
import json
from pathlib import Path

from source_records import SourceRecords
from rcc_refcert.workflows import from_task_counts

names = ["B8P26", "C2M0005", "C2M0002", "C2M0015", "C2M0010"]
with SourceRecords() as source:
    ids = {row["card"]: tid for tid, row in source.tasks.items()}
    records = {name: source.get(ids[name]) for name in names}

for name, record in records.items():
    print(name, record["submitted_qasm_sha256"])
print(records["C2M0005"]["submitted_qasm"])

tasks = json.loads(Path("protocol/manifest.json").read_bytes())
masks = {row["name"]: int(row["xor"], 16) for row in tasks}


def corrected(name):
    raw = records[name]["counts"]
    mask = masks[name]
    return {format(int(w, 2) ^ mask, "0104b"): n for w, n in raw.items()}


for event in ("full", "local"):
    path = Path(f"inputs/{event}-104.json")
    obs = json.loads(path.read_bytes())["observations"]
    pair = from_task_counts(
        corrected("C2M0005"),
        corrected("C2M0002"),
        bit_mapping=obs["bit_mapping"],
        event=obs["event"],
    )
    print(event, [task["hits"] for task in pair["tasks"]])
```

Each task has 1,024 shots. Expect `full [996, 3]` and `local [561, 159]`.
Omitting the XOR gives `full [3, 8]` and `local [561, 124]`. The target
mask has even parity on each local check, so the target's 561 hits alone
cannot detect this error. In the raw words, the rightmost bit is
`c[0]`. The compact CSVs already include the correction.

For all 704 tasks, run `python3 -B verify_from_raw.py` in the same
directory. See `SCIENTIFIC_REPLAY.md` for the full-width export and
`python3 -B read_dataset.py pilots` for the simultaneous-readout counts.

</details>

### Keep the readout width fixed when changing the circuit

On Shenglian we measured the same seven sites in 24-, 44- and 54-qubit
preparations. To separate changes in preparation from changes in readout
width, we also ran a seven-qubit crop with all 54 channels active.
The three checks passed on **41.61%** of crop shots and **38.90%** of
full-preparation shots. Across 128 matched pairs, the estimated difference
(crop minus full) was +2.71 percentage points. Under the declared pairing and sampling design, the interval
ran from −3.23 to +8.35 points. Both directions remain possible. The two budget tests shared 512 reference tasks.

Run `python3 -B read_dataset.py endpoint crop-minus-full-fifty-four`
in the extracted [Shenglian dataset](https://doi.org/10.5281/zenodo.25215737) (reader or complete edition) to inspect the
paired comparison. See the [dataset guides](#trace-the-evidence) for both
processors.

## Reuse a design on a different device

1. **Fix the budget and resource model.** Specify the initial state, allowed
   dynamics, auxiliary systems, cost unit, output, tolerance and branch rule.
   A free supply of pure qubits changes the reset argument. Keep the proof
   with the [model worksheet](MODEL_PROOF_OBLIGATION.md).
2. **Test the probe against a competing state.** Dephasing in the product
   basis of the A setting preserves every A-basis outcome probability.
   The complementary setting tests coherence in that basis. Combining the
   two settings requires a common preparation, calibrated effects and a
   joint sampling plan. [Choose a probe](AGENT_GUIDE.md#choose-a-window-or-design-a-probe)
3. **Map the circuit.** Choose connected edges, compile target and reference,
   and verify the physical sites, measurement axes, sign masks and bit order.
   Use address probes and matched controls. Before collection, record the
   event, sampling unit, estimator and allocation of error risk.
4. **Decode before pooling.** Undo the registered sign mask for each task
   and score the event on its joint outcomes. Keep the original denominator.
   This relabeling leaves physical readout errors to be characterized.
   Preserve pairings, shared references and shared shots in the analysis.
   [Plan and replay a task-level test](REPLAY_RESEARCH_INPUTS.md#test-a-reset-budget-and-reuse-its-definitions)

## Trace the evidence

Each companion dataset (Baihua and Shenglian) includes a guide to the results
(`SCIENCE_GUIDE.md`) and commands to reproduce them (`SCIENTIFIC_REPLAY.md`).
Use the reader edition to verify the archived results or the complete
edition to trace them back to individual task records and circuits.

- **Baihua.** Find both [statistical margins](../README.md#experiments-on-quantum-processors)
  in `endpoints_and_bounds.json`. Trace them to the task counts in
  `tables/primary_events.csv` and the graph and sampling plan in `protocol/`.
  See `calibration_budget.md` for sensitivity to the sampling unit.
- **Shenglian.** In `SCIENCE_GUIDE.md` and `endpoints_and_bounds.json`, look up
  the `scale_windows` module for the seven-site event on the full 54-qubit
  preparation and `reference_dependence` for the four-qubit ranking reversal.

[Sections III–V of the RCC paper](https://arxiv.org/html/2509.18205v5#S3)
relate final-state measurements to preparation bounds and explain what
structure a window can resolve. See the [experiments in the paper](PAPER_MAP.md#experiments-in-the-paper)
for the corresponding measurements and page numbers.
