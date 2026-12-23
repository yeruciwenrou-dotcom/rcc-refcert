# RCC paper-to-code map

The [RCC paper](https://arxiv.org/abs/2509.18205v5) proves a rigorous lower
bound on optimal quantum circuit complexity over all admissible histories
that prepare a target within tolerance. The proof starts with structural
fairness and a physical reference. The software lets you check a model,
evaluate the bound from final-state evidence and compare it with the cost
of a feasible circuit. The [one-qubit calculation](END_TO_END_EXAMPLE.md)
follows those steps from the resource assumptions to a proven optimum.

> **Manuscript alignment.** Section and equation numbers follow
> [version 5 of the RCC manuscript](https://arxiv.org/abs/2509.18205v5).
> The archived 0.5.0 reference report cites [version 4](https://arxiv.org/abs/2509.18205v4).
> The three reference calculations are unchanged.

## Theory-to-software chain

| paper layer | role in RCC | repository responsibility |
|---|---|---|
| Section II | formulates structural fairness and defines reference-contingent physical generation models and their qualification conditions | represents a finite-control instance with explicit references, controls, channels, codewords, and halting semantics |
| Appendix F | constructs admissible native models, including an approximately universal qubit state-generation family, and proves the class is nonempty and nontrivial | reproduces rank coding, reference balance, selected nontrivial-generation constructions, and global-reset witnesses |
| Appendix H | identifies finite-control semidensities, characterizes fixed-size domination by H.3, and supplies H.4/H.6 sufficient constructions | implements the realization, fixed-point, domination and certificate checks in H.1–H.4 and the gain–cost check in H.6. H.5 gives additional perturbation margins |
| Section III and Appendix A | derive the RCC lower bound from the complete model hypotheses | evaluates uniform-reference exact-spectrum smoothing and canonical cost inversion under declared model inputs; the paired-reset example also verifies a matching one-slot preparation |
| Section IV and Appendices B–D | convert terminal-state evidence, support treatment, calibration, and multiple audit paths into one-sided RCC lower-bound certificates | uses fixed-size counts, Hoeffding and Clopper–Pearson endpoints, fixed effects on the target and reference, known binary readout, and complete projective histograms. Compatible witnesses share a joint coverage ledger. A projected branch can carry a retention-weighted state reading |
| Section II.D, Section V and Appendix E | define the state-side RCC value and reference-compatible observation windows | evaluates state-side RCC complexity in explicit subsystems using a uniform product reference and declared control bandwidth, including local/correlation contributions and candidate trajectories |

## Experiments in the paper

The [104-qubit Baihua experiment](https://arxiv.org/pdf/2509.18205v5#page=18) tests a single
event defined by 52 stabilizer checks (Sec. IV.C and Appendices D.1 and D.5).
The [four-qubit Shenglian experiment](https://arxiv.org/pdf/2509.18205v5#page=22) compares
Bell measurements on different pairs of qubits (Sec. V.D).
The [data statement](https://arxiv.org/pdf/2509.18205v5#page=33) also identifies a separate
Shenglian study that uses the same seven-qubit window on systems of up to
54 qubits. See the [experimental methods](EXPERIMENTAL_METHODS.md#trace-the-evidence)
for the data and analysis files.

## Implemented objects

| paper object | implementation | executable responsibility |
|---|---|---|
| finite syntax states $S$ | `FiniteControlModel.syntax_states` | finite parser and control graph |
| physical controls $Q$, spaces $K_q$ | `FiniteControlModel.control_dims` | heterogeneous direct-sum blocks |
| codeword $c_{s,a}$, length $\ell_{s,a}$ | `Action.codeword` | prefix check and the single code-weight insertion |
| successor $\nu(s,a)$ | `Action.successor` | deterministic continue or halt transition |
| continuing CP branches | `Action.continue_kraus[(q,r)]` | unweighted physical branches, including rectangular maps |
| terminating CP map | `Action.halt_kraus[q]` | unconditional output channel |
| initial state $\Omega_0$ | `FiniteControlModel.initial_blocks` | normalized transient start state |
| transient map $\mathbb T$ | `apply_transient_map`, `transient_matrix` | code-weighted continuation |
| halt map $\mathbb H$ | `apply_halt_map`, `halt_matrix` | code-weighted terminating output |
| H.1 realization identity | `depth_contribution_by_maps`, `depth_contribution_by_enumeration` | independent depth-by-depth regression |
| H.2 least fixed point | `truncated_semidensity` | monotone finite partial sum |
| H.2 linear branch | `linear_fixed_point` | full-transient spectral-radius gate and solve |
| H.3 minimum value-map candidate | `linear_value_choi_envelopes` | constructs $\mathbb H(I-\mathbb T)^{-1}$ blocks after the same gate |
| H.2 stable inverse and H.3 candidate construction | `prepare_bellman_choi` | prepares a full-space linear candidate with resource and numerical diagnostics; verification is a separate step |
| H.3 proof object $X_x=J(\mathbb W_x)$ | `BellmanChoiCertificate`, `verify_bellman_choi` | supplied Choi, Bellman, and output-domination checks with a propagated constant correction |
| H.34 minimum constant | `minimum_domination_constant` | resolved-support diagnostics and generalized-eigenvalue calculation |
| H.4 envelopes and coefficients | `ReferencePotentialCertificate`, `verify_reference_potential` | supplied local domination and scalar Bellman checks with a propagated constant correction |
| H.67–H.70 local gain–cost | `analyze_reference_gain_cost` | unweighted gains and actual weighted Kraft sums |
| H.72 initial coefficients | `GainCostReport.initial_coefficients` | fixed-instance values; family supremum remains analytic |
| H.76 completion | `suggested_code_length`, `suggested_codeword` | deterministic prefix-code witness without model mutation |
| H.28 Choi composition | `precompose_choi_with_kraus` | transpose/conjugate convention |
| F.3 rank code and occupancy | `encode_word`, `decode_word`, `occupancy_factor` | exact whole-word domain and unused-rank rejection |
| F.4 natural $C>1$ example | `natural_c_gt_one_interval` | certified decimal truncation interval |
| F.5 nontrivial generation | `make_f5_two_qubit_witness` | maximally mixed reference to reset state to Bell state |
| global-reset family | `global_reset_family_constants` | fixed-size $C_n^\star=2^n$ values and non-uniformity witness |
| one finite model | `audit_model`, `ModelAnalysis` | H.1, H.2, and H.34 kept as separate outcomes |
| bundled case | `CaseStudy`, `audit_case` | model, supplied proof objects, and declared expectations |
| complete finite-control reference evidence | `audit_reference_suite`, CLI `reproduce` | deterministic structured result and Markdown report |
| reusable finite inputs for H.3/H.4 and supported terminal-state routes | `save_analysis_bundle`, `verify_analysis_bundle`, CLI `bundle` | software container for raw model/proof arrays, controls and requests; fresh matrix checks and comparison with historical results |
| fixed end-to-end bridge | `paired_reset_example`, `examples/paired_reset_lower_bound.py` | one declared model from program semidensity through $D_{\max}^{0}$ and Theorem 3.1 to a tight one-slot result, using Appendix A's canonical inversion and an explicit feasible program |

The [cost workflow](COST_AND_WINDOWS.md) adds a finite-model preparation-cost
calculation: an exact unweighted reference-envelope budget excludes shorter
programs, and executed candidates supply feasible upper bounds. This budget
calculation is separate from the code-weighted H.70 sufficient test. The
window workflow applies the uniform-product-reference state-side expression
to reduced states and reports its bipartition identity with mutual information.

## From executable evidence to RCC results

| RCC element | connection to the package |
|---|---|
| reference consistency `RCon` | the reference background, processes and resource coordinates describe one coherent physical generation model; each application supplies the interpretation of its initial resources, outputs, controls and costs |
| faithful transcription `TC` | every admissible physical history must be covered by the declared interpreter with the specified output error and length bound; this requires the application's compilation argument |
| semantic reference admissibility `RA` | the full program semidensity must be dominated by a target-independent constant uniform over the declared family; H.3/H.4/H.6 provide certificate routes within their respective scopes |
| $\sup_n C_n^\star<\infty$ | fixed-size calculations become a family result through a uniform bound in the scale parameter |
| main RCC lower bound | combines `RCon`, `TC`, and `RA` with the remaining theorem hypotheses |

The paper establishes the general theorem and exhibits qualified families.
For a custom model, state the physical reference and transcription arguments
alongside the evidence for reference admissibility.

Section II.D, Eq. (II.14), defines the state-side linear leading term
$C_R=D(\rho\Vert\sigma_R)/g_R$. Theorem 3.1 retains its spectral, smoothing
and description corrections before cost inversion. The
[scientific scope](SCIENTIFIC_SCOPE.md#from-state-information-to-process-cost)
explains how this state quantity, the complete lower bound and the process
optimum differ.

## Worked end-to-end bridge

The [paired-reset example](END_TO_END_EXAMPLE.md) connects the following
calculations in one declared model:

| stage | executable value | paper connection |
|---|---|---|
| physical model | $\sigma_R=I/2$, paired terminal resets, codewords `0` and `1` | Appendix F, Eqs. (F.41)–(F.44) |
| program semidensity | $M_U=I/2$, trace $1$, nonhalting mass $0$ | Appendix H, H.1–H.2 |
| fixed-model qualification | $C^\star=1$; supplied H.3/H.4 candidates pass; H.77 residual $0$ | Appendix H, H.3–H.4 and Eqs. (H.67)–(H.77) |
| endpoint gap | $D_{\max}^{0}(\lvert0\rangle\langle0\rvert\Vert I/2)=1$ bit | Appendix A, Eqs. (A.6)–(A.7) |
| RCC reporting unit | $1\thinspace{\rm st}_R=g_R=1$ bit | Section II, Definition 2.6 |
| main lower bound and cost inversion | $g_R=1$, $a=\gamma=\chi_U=0$, hence $C_{\rm opt}^{(0)}\ge1$ slot | Section III, Theorem 3.1 and Eq. (III.1); Appendix A, Eqs. (A.45)–(A.46) |
| matching upper-bound witness | program `0` prepares the target exactly in one slot, hence $C_{\rm opt}^{(0)}\le1$ and the fixed-model value is $1$ | declared paired-reset model and executable program semantics |

The software computes the finite matrices and checks supplied proof objects.
The physical reference meaning, complete-domain identification, exact
transcription, and fixed-family scope remain explicit analytic inputs. Their
combination with the RCC theorem yields the lower bound; the separately
verified one-slot program makes that bound tight for this fixed model.

## Complete framework

`rcc-refcert` implements finite-control qualification, terminal-state bounds,
finite-model cost intervals and subsystem windows as mapped here.
The [RCC paper](https://arxiv.org/abs/2509.18205v5) presents the complete physical
model and lower-bound framework, including transcription, family-level
arguments, finite-sample auditing, windowed RCC, dynamical witnesses, and the
Complexity Window Thermodynamics (CWT) interfaces.

The broader results have distinct roles:

| paper location | broader theoretical scope |
|---|---|
| Section V and Appendix E | general reference-compatible observation windows. Implementations include subsystem reductions with a uniform product reference and finite projective windows with declared block ranks |
| Section VI and Appendix I | conditional interfaces with dynamics, energy–entanglement resources and CWT on aligned objects and scales |
| Appendix A.10 | cross-model cost comparisons requiring reference domination and resource compilation |
| Section VII.C | exact finite-dimensional structural allocation identities, followed by Conjecture 7.1 on a broader physically calibrated reference covariance |

For a worked change of reference, the [state-series guide](REPLAY_RESEARCH_INPUTS.md#compare-a-state-series-with-a-physical-reference)
calculates the background charge and target-dependent correction in bits,
globally and for reduced states. The broader physical covariance proposed in
Conjecture 7.1 remains open.

## Terminal-state calculation interfaces

| paper location | implemented responsibility | implementation |
|---|---|---|
| Appendix A.5 | process-to-information inequality for any admissible history, used under the declared model hypotheses | `bounds/contracts.py`, `bounds/api.py` |
| Appendix A.6, Theorem A.1, Eqs. (A.40)–(A.41) | exact spectrum cap and normalized trace-distance smoothing against the uniform reference | `bounds/information.py` |
| Appendix A.7 and Appendices C.1–C.2 | canonical inversion with conservative scalar endpoints and declared cost units | `bounds/scalar.py`, `bounds/api.py` |
| Eqs. (C.15)–(C.17), (C.26) and (D.46) | Same-effect target and reference responses, hypothesis-test eligibility, joint coverage and the strongest valid cost bound for the task | `bounds/effects.py`, `bounds/information.py` |
| Eq. (C.18) and Appendix D.3 | convert a fixed-projector probability lower endpoint to a one-shot information lower bound | `bounds/information.py` |
| Appendix D.1, Eq. (D.5) | one-sided Hoeffding endpoint for a predeclared projector and fixed-N iid sampling | `bounds/contracts.py`, `bounds/information.py` |
| Appendix D.1, finite-sample alternatives to (D.5) | Enclose one-sided Clopper–Pearson endpoints. The software also designs fixed-size acquisitions for a response or cost threshold using binomial power. | `bounds/binomial.py`, `bounds/planning.py` |
| Appendix D.5, Eq. (D.38) | Invert a known binary readout over the observed confidence region, with explicit empty and uninformative cases. | `bounds/effects.py` |
| Appendix D.5, Eq. (D.40) (binary calibration box) | Propagate finite-sample Clopper–Pearson probe intervals for false-positive and false-negative rates onto ideal responses under a common binary readout channel. | `bounds/finite_calibration.py` |
| Appendix D.6, audit-record requirements (pp. 64–65) | model, path, calibration, reference, and evidence fields for the implemented scalar routes | `bounds/records.py` |
| Appendices H.3–H.4 | verify a supplied proof object and transfer its usable upper constant into the task | `bounds/certificates.py` |
| Software extension for independent tasks | Use one response per hardware task to [test a reset budget](REPLAY_RESEARCH_INPUTS.md#test-a-reset-budget-and-reuse-its-definitions), [plan the allocation](REPLAY_RESEARCH_INPUTS.md#plan-independent-tasks), [compare paired event rates](REPLAY_RESEARCH_INPUTS.md#compare-paired-event-rates), or [combine stratified groups](REPLAY_RESEARCH_INPUTS.md#mix-fixed-strata-and-reuse-reference-evidence). | `bounds/task_observations.py`, `bounds/task_planning.py`, `bounds/paired_observations.py`, `bounds/stratified_observations.py` |

Appendix D.1 supplies the sampling guarantees. Appendix D.5 propagates them
through a known readout channel in the fixed-effect route (`bounds/effects.py`)
and through a finite-sample binary calibration box in the calibrated
reset-budget route (`bounds/finite_calibration.py`); general multi-outcome and
leakage calibration regions in Eq. (D.40) remain outside the implemented binary
routes. These process
calculations use the declared no-leakage support. The record schema adds exact input
snapshots, hashes, and same-version replay to the paper's reporting fields.
The H.3/H.4 adapter retains the matrix kernel's numerical evidence level.
Full assumptions and the fixed eight-output example are in
[Terminal-state bounds](TERMINAL_BOUNDS.md).

## Finite histogram calculation

For the uniform reference on dimension $d$, a complete projective measurement
with ranks $r_i$ induces weights $u_i=r_i/d$. Its classical algebra
$\mathrm{span}\{P_i\}$ replaces each block by its maximally mixed state with
the measured mass. Equation (V.13) gives the general lower bound. In the
measured classical algebra, the reading equals $D(p\Vert u)/g_R$ by
Appendix E, Section 7, Eqs. (E.32)–(E.33). The full quantum state has
this same reading exactly when coherences between blocks vanish and each
occupied block is maximally mixed on the range of $P_i$. For a containing
quantum algebra, the counts give a one-sided lower bound by data processing.
The counts workflow applies D.32 to the full
predeclared alphabet of size $m$. For $m>1$ it uses the upper enclosure of
$t=\min(1,\sqrt{\ln[(2^m-2)/\delta]/(2N)})$ in total variation about the
empirical histogram $h$. For $m=1$ the only possible distribution is known.

**Lower endpoint.** If the TV ball contains $u$, its minimum KL divergence
is zero. For $0 \lt t \lt T(h,u)$, sort $h_i/u_i$. Raise ratios below a common level
$a$ and lower ratios above a common level $b$, moving mass $t$ on either
side. The resulting $q_i=\min(\max(h_i,a u_i),b u_i)$ is normalized. To see
optimality, the stationarity condition for normalization and the TV constraint
requires the KL gradient $(\ln(q_i/u_i)+1)/\ln 2$ in bits to be constant on each of the sets
$q_i > h_i$ and $q_i \lt h_i$. At an unchanged coordinate the TV subgradient fills
the interval between these constants. The clipped ratios meet these conditions,
and $a\le b$ gives a nonnegative TV multiplier. Convexity establishes the
minimum. At $t=0$ use $h$ directly. Thresholds and masses use rational arithmetic.

**Upper endpoint.** The entropy continuity bound with $v=\min(t,1-1/m)$ gives
$|H(p)-H(h)|\le h_2(v)+v\log_2(m-1)$. The reference cross-entropy varies by
at most $t\log_2(u_{\max}/u_{\min})$. Add both terms to $D(h\Vert u)$ and
cap at $\log_2(1/u_{\min})$. Divide both endpoints by the same $g_R$. The
upper endpoint encloses the classical block reading even at unequal ranks.

**One-shot information and cost.** At preparation tolerance $\epsilon$,
contractivity and the triangle inequality give an effective radius
$s=\min(1,\epsilon+t)$. To cap every frequency at $z u_i$ requires removing
$\sum_i(h_i-zu_i)_+$ mass. For $z\ge1$ the other coordinates have enough room
to receive it, so this mass is precisely the smallest TV displacement for that
cap. The smallest feasible $z\ge1$ gives a lower bound $\log_2 z$ on the
smooth one-shot information. When $z>1$ the upper-threshold outcomes witness
the floor as a pooled effect. Eligible process models use C.4 cost inversion;
all calculations share the same joint event. Distinct acquisition events spend
their allocated failure probabilities once (D.46). All reported numerical
endpoints are rounded outwards. The implementation works with the outcome
counts and ranks without expanding a spectrum of length $d$.
