# Test a reset budget or compare states under different references

This guide covers RefCert's task-level hardware count workflows (up to 1,024
measured bits) and state-series comparisons against physical or exact diagonal
references, plus two worked external-data examples. To build a preparation
model or design a probe first, see [Model a preparation and choose a probe](AGENT_GUIDE.md).

| What you want to do | Start here |
| --- | --- |
| Compare a state series against a Gibbs or exact diagonal reference | [Compare a state series with a physical reference](#compare-a-state-series-with-a-physical-reference) |
| Test a pure-reset budget from sparse task histograms and reuse definitions | [Test a reset budget and reuse its definitions](#test-a-reset-budget-and-reuse-its-definitions) |
| Plan how to split tasks between target and reference | [Plan independent tasks](#plan-independent-tasks) |
| Compare paired preparations, fixed strata, or finite binary readout calibration | [Paired event rates](#compare-paired-event-rates) · [Fixed strata](#mix-fixed-strata-and-reuse-reference-evidence) · [Binary calibration](#propagate-finite-binary-readout-calibration) |
| Interpret coverage, spectral boundaries, or transfer to a new acquisition | [Budget coverage](#interpreting-a-reset-budget-and-its-coverage) · [Spectrum boundaries](#replaying-near-a-spectrum-boundary) · [Bring a model to another acquisition](#bring-a-model-to-another-acquisition) |
| Replay published third-party hardware records | [IBM Osaka counts](#compare-two-preparations-on-ibm-osaka) · [Delft Bell reader](#delft-bell-counts) |

## Compare a state series with a physical reference

Against the uniform reference at control bandwidth $g_R$ bits per slot, the state-side RCC reading on subsystem $A$ is $(\log_2 d_A-S(\rho_A))/g_R$ in R-structons. Supplying a second physical reference $\sigma$ lets you compare the same target series against a different background: each window compares $\rho_A$ with the reduced reference $\sigma_A$ and reports relative entropy and unsmoothed max-relative entropy in bits.

Prepare one NPZ file with a numeric array of kets (one row per frame), a real coordinate vector, and a reference density matrix. List the tensor factors in most-significant-first order. For a two-spin example an input specification looks like this:

```json
{
  "ket_array": "states", "coordinate_array": "times", "reference_array": "sigma",
  "dims": [2, 2], "labels": ["a", "b"],
  "windows": [{"id": "spin_a", "keep": ["a"]}],
  "partition": {"left": ["a"], "right": ["b"]},
  "g_bits": 2, "scale_source": "declared comparison scale, 2 bit/st_R",
  "source": "two-spin quench with time in inverse coupling units",
  "reference_source": "thermal density in the same ordered basis"
}
```

Add `expected_sha256` to check the original NPZ bytes at import. The request embeds the selected arrays. Identical frames share the same encoded ket and retain separate coordinates.

```sh
rcc-refcert window import-series states.npz spec.json > series.json
rcc-refcert window analyze series.json --bundle states.rccbundle \
  --csv states.csv --plot states.svg
rcc-refcert bundle inspect states.rccbundle
rcc-refcert bundle verify states.rccbundle
```

In the CSV, `uniform_state_rcc_unit`, `uniform_bits_per_st_R` and
`uniform_scale_source` give the unit, bandwidth and source for
`uniform_state_rcc` on each row. The relative entropy against the supplied
reference is reported in `supplied_D_bits`.

For a region of dimension $d$, the reference charge $Q=\log_2 d-S(\sigma)$ depends only on the background. The transfer defect $\delta=D(\rho\Vert I/d)-D(\rho\Vert\sigma)-Q$ gives the remaining change in relative entropy for this target. Both use bits.

Uniform input weights can produce a nonuniform measured reference. To obtain
$D(B\Vert A)$ for two measured distributions, supply B as the state and A as
the reference. The reported reference charge uses $I/d$ as its baseline.

For integer diagonal weights and exactly diagonal density inputs, the transfer defect uses exact integer
coefficients and logarithm bounds of increasing precision. Check
`transfer_defect_status` in JSON or CSV. A resolved zero differs from an
unresolved sign (`numerical_unresolved`, empty CSV value). Positive target
mass outside the reference support gives a defect of negative infinity.
Older bundles replay the recorded calculation. Compare `historical_result`
with `fresh_result` to see how the current calculation treats the same inputs.

The CSV, plot and bundle use the same frame and window values. Install the `plots` extra for figures. For a missing CSV value, inspect the region's status in `--format json`. Even when the supplied-reference comparison is unresolved, you can still read the uniform-reference RCC. To infer a lower bound on preparation cost, you also need a one-shot witness for the target in a qualified model.

```python
import json
from pathlib import Path
from rcc_refcert.workflows import (
    analyze_windows,
    reference_series_from_npz,
    save_workflow_bundle,
)

spec = json.loads(Path("spec.json").read_text())
request = reference_series_from_npz("states.npz", **spec)
result = analyze_windows(request)
save_workflow_bundle("from_python.rccbundle", request, result)
```

### Run the six-spin QuTiP example

From the source tree, install the optional plotting and QuTiP dependencies and choose a new output directory.

```sh
python -m pip install '.[plots]' 'qutip>=5,<6'
python examples/qutip_reference_quench.py ising-run
rcc-refcert bundle verify ising-run/quench.rccbundle
```

The example prepares the ground state of an open six-spin Ising chain at transverse field $h/J=2$ and evolves it at $h/J=0.5$. Change the fields with `--initial-field` and `--final-field`, or change the inverse temperature of the Gibbs reference with `--beta`. The horizontal axis of `quench.svg` is the dimensionless time $Jt/\hbar$. In `flipped.svg`, the same coordinate identifies the original frame. Each state in the second plot comes from applying a Pauli X to site zero of that frame.

Both runs use the same reference and windows. A local unitary leaves the uniform-reference window readings and the partition mutual information unchanged. The Gibbs comparison can distinguish the two families. At the default parameters the global uniform reading stays at 3 st_R across all nine frames. The left three-spin window reads 1.436, 0.625 and 0.760 st_R at $Jt/\hbar=0,3.5,4$, respectively.

### Mixed states and exact diagonal supports

Use `density_series_request(densities, coordinates, reference_density=sigma, **settings)` for density matrices in the same tensor basis. The common settings are `dims`, `labels`, `windows`, `partition`, `g_bits`, `scale_source`, `reference_source` and `source` as above. For NPZ input select `density_array` with shape (frames, d, d) in place of `ket_array`. For a mixed global target the partition information is $S(\rho_L)+S(\rho_R)-S(\rho)$.

An exact diagonal reference or target is specified by nonnegative integer weights in the declared basis, each list normalized by its own sum. The following four-spin request compares the full uniform reference with a background uniform on the subspace whose first two spins are zero.

```python
from rcc_refcert.workflows import analyze_windows, diagonal_series_request

background = [1] * 4 + [0] * 12
request = diagonal_series_request(
    [background, [1] + [0] * 15, [0] * 15 + [1]],
    [0, 1, 2],
    reference_weights=background,
    dims=[2] * 4,
    labels=list("abcd"),
    windows=[{"id": "last_pair", "keep": ["c", "d"]}],
    partition=None,
    g_bits=2,
    scale_source="uniform reference comparison scale",
    coordinate_name="target index",
    reference_source="uniform on 00**",
    source="background, basis state 0000, basis state 1111",
)
result = analyze_windows(request)
```

The background charge is 2 bit. The first two targets have global supplied-reference D of 0 and 2 bit, respectively, with zero transfer defect. The third has positive mass outside the reference support, so D and unsmoothed Dmax are infinite globally. Its last-pair comparison remains finite. The JSON records the exact support status and CSV uses signed infinity. A singular reference supplied as a floating-point matrix instead retains an unresolved comparison where the numerical policy cannot establish support. Its other resolved windows remain available. For nested uniform supports of power-of-two rank, the detailed result also records the exact integer-bit allocation from the support sizes. Other finite entropy and logarithmic values use binary64.

## Test a reset budget and reuse its definitions

Use the built-in fixed-width reset model to test whether preparing a target requires more than $k$ paid single-qubit pure resets: each preparation starts from the uniform state with unital free operations, so any output after at most $k$ resets is bounded above in operator order by $2^k$ times the uniform reference. Supply the joint histogram of each task in each arm. Each task contributes one event frequency to its arm's mean, even when shot counts differ.

For randomized readout flips, undo the declared XOR mask in the raw register order
before writing the CSV. With per-shot masks, undo each shot before histogramming.
With a common mask per task, relabel its bins and retain their integer counts.
Archive the original records and the mask assignment. This classical inversion
preserves shots; directional bias from pulses or state-dependent readout needs separate evidence.

For a version-1 acquired protocol (`sampling.analysis_role: "acquired_protocol"`), set `sampling.analysis_timing` to `prospective`
when the endpoint method and both tail risks were fixed before acquisition.
Cite the dated protocol in `sampling.frozen_method_source`. This field records a
source for the reader; RefCert does not fetch or authenticate the cited document.
For a request in `inputs/`, `../protocol/analysis_timing.json` points a reader to the protocol in the same dataset. An explicit retrospective analysis keeps its endpoints and leaves batch coverage unassigned.

For the reset budget $k$ in `budget.max_resets` and trace-distance tolerance $\epsilon$, the statistical allowance is $m=L_T-\epsilon-2^k U_R$, where $L_T$ and $U_R$ bound the target and reference responses. To exclude that budget, establish that the device implements the model and that the target-arm mean measures the stated target. The independently justified directional transfer errors ($d_T$ bounding target overstatement and $d_R$ bounding reference understatement) must satisfy $d_T + 2^k d_R \lt m$. If an independent argument also gives a deterministic lower bound on the reference response for this acquisition, record it in `budget.reference_floor` with its `source` and `independent_lower_bound`.

```sh
rcc-refcert bound template task-counts > batch1.json
rcc-refcert bound counts batch1.json --details --bundle first.rccbundle
rcc-refcert bundle verify first.rccbundle
rcc-refcert bundle scaffold-next first.rccbundle --out next
```

The synthetic two-qubit example tests a budget of one paid pure reset using outcome `11`.

- **Observed frequencies.** The task means are $27/32$ for the target and $1/4$ for the reference. At tolerance $1/20$ the point margin is $47/160$, or +29.375 percentage points.
- **Statistical endpoints.** With two tasks per arm, the statistical margin is negative. The one-reset budget remains open. The template records a retrospective analysis, so the acquisition has no assigned coverage.

To plot the means, endpoints and margins, add `--plot margins.svg` to `bound counts` with the `plots` extra installed. Task counts use SVG. For state windows, projective readouts and reference series, `window analyze` also accepts PNG and PDF.

The new directory contains the model, reference, event and their source digests. Open `next/next_batch_request.json`. Set the new target identity, tolerance and bit mapping. Review the assumptions against this batch. The scaffold starts in exploratory mode, with task independence and reference pairing undeclared. For confirmatory analysis, fill `sampling.event_selection_mode`, `sampling.analysis_role`, the actual selection source, the method timing and the sampling assumptions. The original task IDs, counts and readout bindings belong to the first acquisition.

For CLI input, use one row per joint outcome, with the header `task_id,arm,bitstring,count` and either `target` or `reference` as the arm. Omit `observations.tasks` or supply an empty list for this import.

```sh
rcc-refcert bound counts next/next_batch_request.json \
  --counts-csv second.csv --bundle second.rccbundle
rcc-refcert bundle verify second.rccbundle
```

### Declare the measured event by name

In setting B of the six-qubit chain on [Shenglian](EXPERIMENTAL_METHODS.md#trace-the-evidence), a shot passes when all three stabilizer parities are even. The [task planning example](#plan-independent-tasks) uses the observed target and reference means from this run. To reproduce the event defined in `inputs/shenglian-six-B.json`, set `observations.event` to the following expression.

```json
{
  "use": "builtin:even_parity_chain",
  "parameters": {"groups": [["c0","c1","c2"], ["c2","c3","c4"], ["c4","c5"]]}
}
```

`bit_mapping` maps platform strings to these names. The event can also be a concrete JSON condition. Use `{"bit":"c0","equals":1}` for a measured bit value, `{"axes":["c0","c1"],"parity":"odd"}` for odd parity, and `{"all_of":[...]}` to require every listed condition on the same outcome. An explicit finite set uses `{"axes":["a","b"],"accepted":["01","10"]}`. An even parity on two bits tests equality of their values. A threshold such as `{"at_least":2,"of":[...]}` accepts outcomes satisfying at least two of its declared conditions on the same shot. Sparse histograms can declare up to 1,024 measured bits, with at most 16 nesting levels and 1,024 conditions per event.

| Installed task definition | Input | Meaning |
| --- | --- | --- |
| `builtin:paid_pure_reset_v1` | `budget.width` | Fixed-width unital free operations, initially uniform register, one paid single-qubit pure reset per slot |
| `builtin:uniform` | `budget.width` | Uniform initial state on that register, supplied in the optional `budget.reference` field |
| `builtin:even_parity_chain` | `groups` | Every listed group has even parity |
| `builtin:exact_bitstring` | `axes`, `bitstring` | One specified outcome in logical axis order |
| `builtin:ghz_z_support` | `axes` | The all-zero and all-one outcomes in the declared Z measurement |

For a concrete file, set `observations.event` to `"event.json"`. CLI paths in the request are relative to the request file. With `--defs-dir my-definitions`, the short name `my_event` looks up `my-definitions/my_event.json` first. The `builtin:` prefix always selects the installed definition. The same lookup applies to `budget.model` and `budget.reference`. The explicit model and reference must satisfy the reset calculator's fixed contract. A changed free resource calls for a separate model argument.

The bundle stores expanded definitions and their digests. Its replay uses the saved contents. In Python, `prepare_task_request(request, defs_dir=..., base_dir=...)` snapshots all three definitions before analysis and saving. `from_task_counts` and `read_task_counts_csv` accept the same event expressions and lookup directories.

For an executable second batch with unequal denominators, use the following illustrative histograms or replace them with your own:

```python
import json
from pathlib import Path
from rcc_refcert import bound_from_counts
from rcc_refcert.workflows import from_task_counts, save_workflow_bundle

request = json.loads(Path("next/next_batch_request.json").read_text())
obs = request["observations"]
request["budget"].update(target_id="Second two-qubit preparation", epsilon="1/20")
obs["bit_mapping"] = {
    "axes": ["a", "b"],
    "registers": [{"name": "c", "bits_lsb_first": ["a", "b"]}],
}
target_histograms = {
    "00017": {"11": 3, "00": 1},
    "9007199254740993": {"11": 1, "00": 1},
}
reference_histograms = {"ref02": {"11": 1, "00": 6}}
request["observations"] = from_task_counts(
    target_histograms,
    reference_histograms,
    bit_mapping=obs["bit_mapping"],
    event=obs["event"],
)
result = bound_from_counts(request)
save_workflow_bundle("second_python.rccbundle", request, result)
```

Each arm accepts a histogram, a list of histograms, or a mapping from task IDs to histograms. Copy the resulting bundle to another directory or machine and run `bundle verify` there. Inspection checks stored bindings. Verification recalculates from the archived observations or arrays. Task calculations use exact rational endpoints. State-series replay checks the recorded calculator revision and compares names, units, coordinates and support decisions. For exactly diagonal inputs, the uniform deficit, its scaled value, and mutual information use relative tolerance only. A zero and a positive value therefore differ even below the usual absolute tolerance. Ordinary binary64 comparisons use relative and absolute tolerances of $10^{-10}$. For ill-conditioned local D, Dmax and the associated defect the comparison uses that quantity's conditioning estimate, capped at $10^{-5}$ bit. A finite-to-unresolved precision crossing is reported by quantity; the full archive comparison remains a mismatch.


## Plan independent tasks

Save the six-qubit plan below as `task-plan.json`. Run `rcc-refcert bound plan-tasks task-plan.json` or call `rcc_refcert.plan_task_counts(request)`. Each independent task contributes one response, regardless of its shot count.

```json
{
  "schema": "rcc-refcert.task-count-plan", "schema_version": 1,
  "max_resets": 1, "epsilon": "1/20",
  "target_risk": "1/2000", "reference_risk": "1/1000",
  "max_tasks_per_arm": 4096,
  "scenario": {"target_response": "10441/16384", "reference_response": "16833/131072"}
}
```

At perfect contrast the smallest total is 37, including target/reference splits from 13/24 through 17/20. Holding the two responses at the specified values gives 90, with admissible splits 33/57, 34/56 and 35/55. These minima demand a strictly positive allowance on the same conservative endpoint grid used for observations. Task-to-task variation changes the realized endpoint. Predicting statistical power requires a model for that variation. For independent shots within a binomial design, the existing command is `bound plan`.

## Compare paired event rates

A paired comparison asks whether two preparations give different responses to the same measured event. Each task contributes its own hits divided by its actual shots. The contrast is the target-arm rate minus the reference-arm rate for each planned pair.

Use the same `bound counts` command and long CSV as above. A version-2 task-observation request gives each arm a label and lists the planned task IDs. This two-pair example groups the pairs by acquisition block.

```json
{
  "schema": "rcc-refcert.task-observation-request", "schema_version": 2,
  "observations": {
    "bit_mapping": {"registers": [{"name":"c","bits_lsb_first":["z"]}],"axes":["z"]},
    "event": {"bit":"z","equals":1}, "tasks": []
  },
  "comparison": {
    "target_label":"cropped preparation", "reference_label":"full preparation",
    "pairs":[
      {"pair_id":"P1","target":"001","reference":"002","block":"A"},
      {"pair_id":"P2","target":"003","reference":"004","block":"B"}
    ]
  },
  "sampling":{
    "method":"paired_geometric_v1", "independent_unit":"pair",
    "independent_fixed_units":true, "risk_per_tail":"1/2000",
    "selection_mode":"prespecified", "method_timing":"prospective",
    "design_source":"the experimenter's fixed acquisition and analysis plan"
  }
}
```

The roster binds the direction of the difference and the task identities. Optional `pair_id` and `block` columns in the CSV must agree with it. A missing planned task leaves the planned contrast unresolved. The report retains the available complete-pair mean and the missing IDs. A bundle preserves this partial result for replay.

Choose the independent unit and method from the sampling design. With `pair`, the estimand gives every pair equal weight and allows dependence within a pair. With `block`, the calculator first averages differences within each block and gives every block equal weight. Unequal block sizes can therefore change the point estimate. Dependence within a block is allowed. Exploratory selection or undeclared independence gives a descriptive result.

`paired_geometric_v1` applies the task geometric lower bound separately to $(1+D)/2$ and $(1-D)/2$ for the selected unit differences $D$. The two transformed endpoints give an outward interval on the difference scale. `paired_hoeffding_v1` uses the declared per-tail risk $a$ and radius $\sqrt{2\ln(1/a)/n}$ for $n$ independent units in $[-1,1]$. Both intervals cover the specified mean difference with probability at least $1-2a$ under the declared design. The sign decision uses the exact stored endpoints.

Python callers can fill `observations` with `from_task_counts` using task-ID dictionaries, then call `bound_from_counts` and `save_workflow_bundle` as above. To retain observations from an acquisition missing an entire arm, pass `allow_missing_arm=True` when importing its histograms. The next-batch scaffold carries forward the event and clears the roster, selection evidence and independence declaration.

## Mix fixed strata and reuse reference evidence

A version-3 task-observation request describes one acquisition and one family of statistical claims. Supply the same observation mapping, named event and raw task histograms as for paired comparisons. Group rosters bind the planned task IDs to the target or reference arm. A mixture specifies its weights exactly. The calculator averages the individual task rates inside each group, then applies those weights. Thus doubling the shots for one task does not double that task's weight. Any optional CSV `stratum` column must agree with the roster's group name.

This example compares two targets to one reference. Compose the following fields with `"schema": "rcc-refcert.task-observation-request"`, `"schema_version": 3` and `observations` as above. Supply the actual acquisition ID, selection source, task IDs and independence declaration for your experiment.

```json
{
  "sampling": {
    "method": "stratified_task_geometric_v1", "family_id": "windows-AB",
    "acquisition_id": "laboratory-run-7", "selection_mode": "prespecified",
    "analysis_timing": "prospective", "design_source": "frozen experiment plan",
    "independent_fixed_tasks": true
  },
  "design": {
    "groups": {
      "A": {"arm":"target","task_ids":["001","002"],"risks":{"lower":"1/1000"}},
      "B": {"arm":"target","task_ids":["003","004"],"risks":{"lower":"1/1000"}},
      "ref": {"arm":"reference","task_ids":["005","006"],"risks":{"upper":"1/1000"}}
    },
    "mixtures": {"target-A":{"A":1},"target-B":{"B":1},"common":{"ref":1}},
    "contrasts": {
      "A versus common": {"target":"target-A","reference":"common"},
      "B versus common": {"target":"target-B","reference":"common"}
    }
  }
}
```

Family coverage is at least 99.7% under this prespecified design and the declared independence of tasks within each group. Each comparison uses two tails. The union needs three distinct tails for both comparisons together. Both reference uses point to the same archived event identity. This union permits dependence across comparisons. Each coverage identity binds the family, acquisition, raw task contents, event and bit mapping, sampling contract, estimand, tail and risk. Scope a family in a single request. A distinct analysis family has its own coverage statement.

For a designed mixture, allocate group weights summing exactly to one, for example `{"cold":"3/4","warm":"1/4"}`, and supply a lower or upper risk on every group with positive weight for the corresponding endpoint. Multiple mixtures can use the same group bounds. Enter one roster per group even if many comparisons use it. A group represents the equal-task mean for its planned tasks. When input preparations have unequal repeats and should receive equal design weight, use a separate group per input. Broader grouping requires checking the resulting weights against the intended design.

The point estimate always uses actual task denominators. Missing task positions retain their planned share of the group. A known but entirely absent stratum may have an empty roster. `missing_mass_range` varies the missing responses over [0,1] with observed contributions held fixed. Zero weight contributes nothing. The report leaves the family coverage open for incomplete rosters; per-group endpoints require complete groups. Groups without planned tails support descriptive mixtures.

`selection_mode` defaults to exploratory and `analysis_timing` to retrospective. A preselected event analyzed later by a newly chosen method may expose fixed-procedure numerical endpoints when independence is declared. Its `joint_coverage_at_least` remains empty. An exploratory event or undeclared task independence gives point and missing-mass diagnostics only.

For a contrast, optional `reference_multiplier` (default 1) and `epsilon` (default 0) give the statistical margin target lower endpoint minus epsilon minus the multiplier times the reference upper endpoint. Any circuit-cost interpretation requires a separately justified model and physical transfer. Use `bound counts`, `bound_from_counts`, `bundle verify` and `bundle scaffold-next` as above. The next-batch scaffold retains the design weights and planned risks for review and clears the previous task rosters, acquisition identity and coverage declarations.

## Propagate finite binary readout calibration

A version-4 task-observation request uses counts from two known probes to calibrate a binary terminal event. Each series has its own fixed sample size and common Bernoulli probability. Independence and identical distribution of shots are required **within** each series, including across tasks when pooled. The union of the six tail events allows dependence between series. For target and reference observations use the same CLI counts CSV or Python histogram importer as above.

This constructed example asks about one paid pure reset. Supply 360 event hits in 512 target shots and 96 in 512 reference shots. The two calibration records count **errors**: false positives from the zero probe and false negatives from the one probe. Save the request as `calibration.json`.

```json
{
  "schema":"rcc-refcert.task-observation-request","schema_version":4,
  "observations":{"event":{"bit":"x","equals":1},"tasks":[],
    "bit_mapping":{"registers":[{"name":"c","bits_lsb_first":["x"]}],"axes":["x"]}},
  "budget":{"model":"builtin:paid_pure_reset_v1","width":1,"max_resets":1,
    "target_id":"constructed-target","epsilon":"1/20"},
  "sampling":{"method":"finite_binary_cp_v1","origin":"synthetic_fixture",
    "family_id":"calibration-small","acquisition_id":"constructed-run",
    "fixed_n_iid": true,
    "planned_shots": {
      "target": 512, "reference": 512,
      "false_positive": 100, "false_negative": 100
    },
    "risk_per_tail":"1/1000","selection_mode":"prespecified","analysis_timing":"prospective",
    "design_source":"constructed fixed-sample reference example"},
  "calibration": {
    "id": "probe-batch-1",
    "scope": "known probes, same event, setting, support and operating period in this fixture",
    "known_probes":true,"common_channel":true,
    "false_positive":{"task_id":"p0","hits":10,"shots":100},
    "false_negative":{"task_id":"p1","hits":10,"shots":100}}
}
```

In `counts.csv`, use four rows with header `task_id,arm,bitstring,count`: `t,target,1,360`, `t,target,0,152`, `r,reference,1,96` and `r,reference,0,416`. Run `rcc-refcert bound counts calibration.json --counts-csv counts.csv --bundle calibrated.rccbundle`.

The instrument observes $q=(1-p)a+p(1-b)$ for pre-assignment event probability $p$, false-positive probability $a$, and false-negative probability $b$. The counting method uses an outward Clopper–Pearson lower endpoint for target $q$, an upper endpoint for reference $q$, and both tails for each calibration parameter. It supports at most 4,096 shots per series. An incomplete series retains its integer counts. Complete series retain their applicable endpoints. Exploratory selection yields descriptive counts; retrospective method selection leaves the acquisition coverage open.

At fixed $p$, the channel box permits all responses between $(1-p)a_L+p(1-b_U)$ and $(1-p)a_U+p(1-b_L)$. Intersecting this range with the observed interval gives two linear inequalities. The solver handles forward, reversed and zero contrast, and checks that one shared channel can meet both arms' observed constraints. It projects conservative marginal intervals for the two arms. Both projections use the same four calibration tails. Under the declared design the joint failure bound here is 0.006. The claim applies separately to each constructed scenario.

With the smaller probe samples, the corrected lower margin is −7.380 percentage points. Keep the measured arms fixed. For each probe set `hits` to 102 and `shots` to 1,024, and update both `sampling.planned_shots.false_positive` and `sampling.planned_shots.false_negative` to 1,024. The margin rises to +15.109 points. This one-qubit example tests calibration. One pure reset already suffices to prepare any target in the declared model.

To see how weak calibration affects the result, keep the measured arms fixed and set both probe entries in `sampling.planned_shots` to 10. In `calibration`, set `shots` to 10 and `hits` to 5 for each probe. Both corrected response intervals now span [0,1]. Read `observed_q`, `probe_error_intervals`, `corrected_p` and `corrected_margin_lower` in JSON for the exact fractions.

A scope or time period with unverified classical-channel transfer can set `common_channel` to false and retain the observed result. Matching basis-state counts alone does not determine the response on coherent superpositions.

For a further conditional model comparison, take `physical_transfer_scope_sha256` from the first result. An optional `physical_transfer` object binds this value as `scope_sha256`, specifies `layer: "corrected_p_to_model_response"`, `kind` (`hypothetical` or `external_bound`), `target_bias_upper`, `reference_bias_upper`, and a joint `failure_probability` for any supplied uncertain physical conditions (zero for deterministic bounds). Supply the `bias_source`, `target_source`, `reference_source` and `model_source` for this batch. These bounds apply to the two directional residuals after calibration. When the budget does not already suffice for every target at tolerance $\epsilon$ (that is, $\epsilon \lt 1 - 2^{-\max(n-k,0)}$ on an $n$-qubit register), the comparison subtracts $d_T+2^k d_R$ from the corrected margin. With prospective observed counts and applicable external evidence, a strictly positive remainder then rules out every preparation using at most $k$ paid resets, at the joint coverage reported for the model decision. For retrospective analyses, synthetic counts or hypothetical bias bounds, a positive remainder describes what would follow under the stated assumptions. The next-batch scaffold clears observations, probes, scope, selection and physical evidence while retaining the reusable model, reference and event.

## Interpreting a reset budget and its coverage

For a fixed register of width $n$, resetting $\min(k,n)$ qubits and mixing free unitaries prepares any target within trace distance $1-2^{-\max(n-k,0)}$. Thus any budget with $k \ge n$ suffices at every tolerance, and any $\epsilon \ge 1-2^{-\max(n-k,0)}$ already suffices for all targets in this model. A positive statistical allowance then remains available to check the observations and transfer assumptions. When $\epsilon \lt 1-2^{-\max(n-k,0)}$, the calibrated comparison subtracts the supplied weighted physical bias. Its process decision uses the joint coverage after charging any failure risk of that external evidence.

For the measured event and original bit mapping set `sampling.analysis_role` to `acquired_protocol`. Use `counterfactual_mapping` when applying an alternative decoding to the same counts. The output retains the fixed-procedure endpoints and identifies the acquired protocol separately. For a planned paired event and roster, set `sampling.method_timing` to `prospective` for a method fixed by the acquisition protocol, or to `retrospective` when the choice of interval or independent unit was made later. The sensitivity interval retains its endpoints and has no acquisition coverage. Prospective fixed-mixture families count each distinct registered tail once; shared reference tasks reuse the same event. Any reported coverage depends on the declared independent units.

### Acquisition coverage in a saved bundle

Run `rcc-refcert bundle verify first.rccbundle --format json`. Read `fresh_result` for the current inference and `historical_result` for the original declaration. Verification recalculates the recorded procedure from the saved inputs.

A missing confirmation of the bit mapping or analysis timing can leave the numerical endpoints reproducible and `joint_coverage_at_least` unset. Check `acquisition_evidence_required` when present. For a stratified analysis, compare the declared timing with the original protocol. Only supply a missing declaration when the acquisition records support it.

## Replaying near a spectrum boundary

The current binary64 calculation separates the continuous entropy of a reference from its support. The charge diagnostics give an estimated entropy error in bits, using the spectral roundoff scale and the continuity of entropy. The calculation keeps the reference eigenvalues for support checks. On resolved support a density identical to the supplied reference has both relative entropies equal to zero. In other comparisons a precision screen based on the reference condition number can return an unresolved logarithmic comparison. Uniform-reference quantities and resolved windows remain available.

A numerical repair diagnostic can change at roundoff scale while replay still verifies the recorded result. For an ill-conditioned reference, use the fresh numerical status and values when reporting a new comparison. The exact diagonal representation budgets integer-weight vectors and their marginals. A receiver can apply its own `--max-matrix-elements` limit to `bundle verify`; the Python analysis and save calls accept `limits` as well.

## Bring a model to another acquisition

The [proof worksheet](MODEL_PROOF_OBLIGATION.md) records which preparations the model covers. To compare task-level counts against a reset budget, run `bound template task-counts` (alias `task-reset`). For matched tasks, mixtures with fixed design weights or finite binary readout calibration use the `paired`, `stratified` or `calibrated` templates with `bound counts`. Use the `plan-tasks` template with `bound plan-tasks`. For a global reference and its subsystem marginals use `window template reference-series` with `window analyze`. A task-count result can also be saved as a figure with `--plot result.svg`.

The [second-batch Python example](#test-a-reset-budget-and-reuse-its-definitions) preserves task IDs and per-task shot counts from raw histograms through archive verification.

For the independent-task reset test (request v1), record the acquisition and the evidence relating observed responses to the physical model.

1. Add an `acquisition` object with `id`, `device`, `period`, `measurement`, and `origin` (`observed_counts` or `synthetic_fixture`). Record the reference pairing and timing under `sampling`.
2. Run the calculation (with `--format json` or in Python) to obtain `physical_transfer_scope_sha256`. In `physical_transfer`, use this value as `scope_sha256`, set `layer` to `observed_q_to_model_response`, and choose `hypothetical` or `external_bound` for `kind`.
3. Supply the one-sided bounds `target_bias_upper` and `reference_bias_upper`, their joint `failure_probability`, and the sources in `bias_source`, `target_source`, `reference_source`, and `model_source`. Recompute, save, and verify.

The target bias bounds how much the observed target response can overstate the model response. The reference bias bounds how much the observed reference response can understate it. Compare the exact net margin with zero. Each acquisition needs its own evidence.

For finite binary calibration (request v4), declare the origin under `sampling`. Use the corrected response and the residual layer `corrected_p_to_model_response`. The [common-channel check](OUTPUT_CONTRACT.md#task-counts) tests whether one calibration can satisfy both arms and the all-state inequality.

For a model with equal entropy but distinct optimal costs, run `python examples/isoentropic_spectral_skew.py`. For the thermal-field double and its reduced references, run `python examples/tfd_thermal_reference.py --output tfd`.

A model-level exclusion on independent task data needs a prospective method. Set `sampling.analysis_timing` to `prospective` or supply `sampling.frozen_method_source` naming the acquisition record that fixed event, method and tail risks. The statistical endpoints retain their own design assumptions. If tasks name different bases, supply a batch-bound `measurement_equivalence` object only when an independent source establishes their common effective event. Its fields are `basis_labels` (all labels covered), `common_effect` and `source`; recompute the scope digest before adding transfer evidence. Include the uncertainty of that equivalence in the transfer evidence. For a v1 response, the all-state check is $L_T-d_T\le 2^n(U_R+d_R)$. Equality is compatible. A strict violation points to a conflict among the joint statistical and physical premises. The preparation tolerance enters the separate budget witness $L_T-d_T-\epsilon-2^k(U_R+d_R)$. A positive witness excludes protocols that use at most $k$ resets on every branch, subject to those premises. For the built-in model all targets admit trace error at most $1-2^{-\max(n-k,0)}$, including equality. [Model and construction](MODEL_PROOF_OBLIGATION.md)

## Compare two preparations on IBM Osaka

Drótos and Taoutioui recorded [prepare-and-measure counts](https://doi.org/10.5281/zenodo.10723401)
on several processors. Their `metadata_and_results.pdf` identifies `pc001`
as qubit 7 on IBM Osaka. Run the [example](../examples/osaka_pc001.py)
from the root of the [source distribution](../README.md#install-from-source).

```sh
python examples/osaka_pc001.py --bundle osaka.rccbundle
```

At measurement setting `y=1`, outcome `b=1` occurred **3,452 times in 8,192 shots**
for preparation `x=1` and **172 times in 8,192 shots** for `x=2`. The difference
in observed frequencies is 205/512. [Dataset and license](../NOTICE.md#ibm-osaka-pc001-counts)

<a id="delft-bell-counts"></a>

## Decode the Delft Bell records

Download the original `data.zip` from [Hensen et al.'s 2015 Delft Bell dataset](https://doi.org/10.4121/uuid:6e19e9b2-4a2d-40b5-8dd3-a660bf3c0a31)
on 4TU.ResearchData. Place the intact archive in the root of the
[extracted source distribution](../README.md#install-from-source) and run the reader there.

```sh
python examples/delft_bell_counts.py data.zip
```

The reader checks the archive and table SHA-256 hashes, then applies the
detector windows and setting filters from the [authors' analysis](../NOTICE.md#delft-bell-reader).
A trial with two nonclicks counts as a valid outcome. The four settings
contain 53, 79, 62 and 51 trials, with **196 CHSH wins in 245 trials**.
