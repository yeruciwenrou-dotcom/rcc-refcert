# Mathematical and tensor conventions

These conventions specify how the finite-control solver encodes physical channels,
weights terminating programs and checks reference domination. A path has a
physical probability from its quantum operations and a code weight from its
description length. The two enter different calculations. Exact cost recipes
use the physical channels without the code weight. For their target basis,
tensor order, slot costs and window conventions, see [preparation costs and complexity profiles](COST_AND_WINDOWS.md).

## Spaces, support, and block order

A transient block is indexed by `x = (syntax_state, control_state)` and carries
an operator on the Hilbert space declared by that control state. Matrix
realizations use the canonical lexicographic order of syntax labels and then
control labels. Declaration or dictionary insertion order has no mathematical
effect.

The output space is the declared support of the reference. `FiniteControlModel`
requires `reference_state` ($\sigma_R$) to be numerically certifiable as full rank on that space. A
rank-deficient reference in a larger ambient space must be reduced to its
support before model construction. The lower-level
`minimum_domination_constant` function also exposes explicit
support-compatibility diagnostics for Eq. (H.34).

## Program weight and physical weight

Kraus operators in an `Action` are unweighted physical operators. A codeword of
length $\ell$ contributes $2^{-\ell}$ exactly once in the syntax layer.
Equivalently, a composed program carries $2^{-|p|}$.

The trace of each CP branch supplies the Born weight; code length supplies the
syntax weight, exactly once. Each declared action is a total quantum operation
across all its physical outcome branches; continuation versus halt is a
syntax-level choice.

## Halting and subnormalization

Every accepted program has a normalized unconditional output $\rho_p$.
Their code-weighted sum $M=\sum_p2^{-|p|}\rho_p$ is a positive semidefinite
semidensity with $\mathrm{Tr}M=\sum_p2^{-|p|}\le1$.
The missing weight includes infinite code-reading paths and unused branches of
incomplete prefix codes. For example, start in $\sigma_R$ and encode the sole
action, a terminal identity channel, as `00`. Then $M=\sigma_R/4$ and the
missing weight is $3/4$. A finite truncation additionally omits later halting
programs.

Keep this semidensity unnormalized: dividing by its trace changes the program
prior and its Appendix H domination constant. The normalized target states
used for terminal-state smoothing are separate objects.

## Vectorization

Column-major vectorization is used:

$$
\mathrm{vec}(X)=(X_{11},X_{21},\ldots,X_{d1},X_{12},\ldots)^T,
$$

so

$$
\mathrm{vec}(KXK^\dagger)
=(\overline K\otimes K)\mathrm{vec}(X).
$$

The small-model transient and halt matrices are built by applying maps to matrix
units. This is slower than relying on a single Kronecker expression, but makes
direct-sum and rectangular-Kraus conventions easier to audit.

## Choi convention

The frozen convention is

$$
J(\Phi)=\sum_{ij}|i\rangle\langle j|_{\rm in}\otimes
\Phi(|i\rangle\langle j|)_{\rm out},
$$

with tensor order $\mathrm{input}\otimes\mathrm{output}$. Therefore

$$
J(\mathbb W_y\circ\mathbb T_{y\leftarrow x})
=\sum_\mu(K_\mu^T\otimes I)X_y(\overline K_\mu\otimes I).
$$

The code factor is absorbed once as $2^{-\ell/2}$ into the transition Kraus
operators used for this composition. A complex nonsymmetric regression
distinguishes this formula from the common but incorrect
adjoint/no-conjugation alternative.

## Composition order

For actions $a_1,\ldots,a_m$, $a_1$ acts first. The corresponding channel is
$\Phi_{a_m}\circ\cdots\circ\Phi_{a_1}$.

## Fixed point

The least-fixed-point series is primary. `linear_fixed_point` solves with
$(I-\mathbb T)^{-1}$ only if the spectral radius of the entire transient
superoperator matrix is below $1-\mathrm{tol}$. The spectral-radius gate is evaluated on that entire
matrix.

The linear audit also tracks assembly and solve roundoff. Kraus contributions
are bounded before cancellation by their weighted squared Frobenius norms,
using the same working-precision allowance as the certificate verifiers.
The subtraction in $I-\mathbb T$ contributes a separate absolute error estimate.
A computed inverse is checked by its residual before its absolute norm is
used to propagate these errors. The resulting state error includes
$(I-\mathbb T)^{-1}$ amplification, the solve residual, and the formation of the
halting output. H.2 requires the output-error estimate to be at most `tol`.

For H.34, reference whitening adds its own metric residual and matrix/spectral
roundoff. The resulting constant-error estimate must fit
`tol * max(1, constant_estimate)`. These are conservative numerical allowances;
they retain the package's working-precision evidence level. The reported
minimum is a point estimate, with `constant_upper_bound=None`.

## Numerical outcomes and residuals

Floating-point matrix inequalities use the smallest eigenvalue of the Hermitian
symmetrization. Each result records the observed `outcome` separately from its
`evidence`; the current evidence level is `numerical`. Certificate checks retain
the tested residual matrix as well as its scalar diagnostic. A local tolerance
check alone does not control the final domination constant: slowly halting
dynamics can amplify a small local deficit by a large absolute factor.

The Bellman–Choi verifier (H.3) first raises each Choi block by
$p_x I_{\rm in}\otimes\sigma_R$ to cover its PSD deficit. It bounds the remaining
Bellman deficit by $e_x I_{\rm in}\otimes\sigma_R$ and each continuation effect
by $B_{xy}I_{\rm in}$. A nonnegative correction satisfying
$d\ge e+Bd$ then gives a corrected CP supersolution. The initial-state load of
$p+d$, together with the output-domination deficit, bounds the correction to
the candidate constant.

The reference-potential verifier (H.4) converts local matrix deficits to increases
in $a$, $A$, and $b$, using lower estimates of the reference and envelope eigenvalues. For the
raised coefficients it solves

$$
d\ge (b_{+}+A_{+}v-v)_{+}+A_{+}d
$$

and evaluates $a_{+}\cdot(v+d)$.
Both routes include working-precision allowances for matrix operations,
eigenvalues, and scalar sums. A positive Lyapunov vector bounds the residual
of the correction solve; a relative condition number alone is insufficient.

Only blocks that can reach a positive deficit enter that solve. An exact
zero-deficit dark recurrent class therefore does not require a global inverse.
If a correction cannot be resolved, or exceeds `tol * max(1, candidate)`, the
result is `inconclusive` and supplies no usable constant. A passing report
reserves the accepted budget in its returned upper constant.

<a id="h6-gaincost-boundaries"></a>

### Local gain–cost boundaries (H.6)

The local code-weighted gain–cost condition (H.70) has threshold one.
Upper gain estimates include branch-map formation
and spectral-residual allowances, scaled by the reference eigenvalue floor.
A lower estimate above one rejects the local condition; an upper estimate at
most one accepts it. Overlap with the boundary gives `inconclusive`.

Diagonal envelopes with Kraus matrices having at most one nonzero entry per
column admit exact rational gain evaluation on the supplied binary values.
This preserves resolved equality cases. Scalar gain sums, prefix weights and
the ceilings in H.76 use rational comparisons, so floating-point logarithms
cannot shorten a suggested code at a power-of-two boundary. General matrix
estimates may require a longer sufficient code. Computing suggested codewords
leaves the supplied model unchanged. A numerical basis change or Kraus mixing can turn a resolved
equality into an inconclusive boundary and increase the suggested integer
length, while the underlying gain estimates agree within numerical precision.

The matrix checks use working-precision arithmetic. When the propagated
error exceeds the selected tolerance, the verifier reports `inconclusive`.

## Exact scalar bound calculations

The spectrum workflow takes an exact declared spectrum and uses normalized trace distance on a uniform ideal reference support. The fixed-effect workflow takes observed counts and one-sided confidence bounds on the response. Decimal logarithm enclosures and rational endpoints preserve the bound direction; they do not certify NumPy eigenvalues or matrix-input uncertainty. The H.3/H.4 adapter preserves the exact binary value of the propagated numerical upper constant, without replacing it by a shortened decimal. Integer-slot rounding applies only to a declared integer cost domain. Details and budgets are in [Terminal-state bounds](TERMINAL_BOUNDS.md).

When changing a convention, rerun the convention, multiblock and
negative-certificate tests and the frozen reference report.
