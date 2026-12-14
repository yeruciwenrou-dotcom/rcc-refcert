# RCC RefCert reference report

For each finite-control model, the calculations compare the program semidensity with its reference and test whether the action code lengths cover their reference gains. Equation numbers refer to RCC manuscript version 4.

## Run summary

Package: `rcc-refcert 0.5.0rc12`\
Action depth: `1–8`  
Maximum transient continuations: `16`  
Numerical tolerance: `1.0e-10`

Residual diagnostics with absolute value at or below the numerical tolerance are shown as `0`. Certificate upper bounds and their error budgets round upward. Fresh CLI JSON retains the computed finite diagnostics.

| case | purpose | reference result |
|---|---|---|
| `dephase-or-halt` | A transparent one-block model with a closed-form semidensity and tight reference certificates. | pass |
| `multiblock-rectangular` | Exercises direct-sum ordering, unequal block dimensions, rectangular Kraus maps, reference certificates and local gain–cost tests. | expected route failure |
| `dark-nonhalting` | Confirms that a valid nonhalting process keeps its least fixed-point meaning even when the linear inverse is unavailable. | expected boundary |
| Appendix F witnesses | Rank encoding, reference balance, nontrivial generation, and global reset | pass |

The expected outcomes appear beside the computed results for each model. A failed sufficient condition applies to that construction. Other certificates for the same model have their own checks.

## Dephase or halt

A transparent one-block model with a closed-form semidensity and tight reference certificates.

RCC paper map: H.1, H.2, H.3, H.4, H.6.

| check | observed outcome | expected outcome | key value |
|---|---|---|---:|
| H.1 realization | pass | pass | max error 0 |
| H.2 linear fixed point | pass | pass | rho(T) = 0.5 |
| H.34 fixed-model domination | pass | pass | C* estimate = 1 |
| H.3 Bellman–Choi | pass | pass | C <= 1.00000000011; candidate 1; correction <= 1.01e-10 |
| H.4 reference potential | pass | pass | C <= 1.00000000011; candidate 1; correction <= 1.01e-10, C <= 2.00000000021; candidate 2; correction <= 2.01e-10 |
| H.6 gain–cost | pass | pass | s: 1 |

### Numerical diagnostics

- H.1 was checked at action depths 1–8; the maximum spectral-norm difference was `0`.
- The partial sum through 16 transient continuations has output trace `0.999992370605`.
- The linear solve has condition number `2.000e+00` and residual `0`.
- The full transient-space spectral radius is below one; numerical assembly and solve errors are propagated to the output.
- H.34: fixed-model minimum estimated from Appendix-H Eq. (H.34).
- `minimum Bellman–Choi value-map certificate` has minimum PSD residual eigenvalue `0`.
- `tight C=1 reference-potential certificate` has minimum scalar Bellman margin `0`.
- `positive-margin reference-potential certificate` has minimum scalar Bellman margin `0.5`.

### Local gain–cost and prefix-code diagnostic (H.6)

Each sum weights the local reference gains by the codeword probabilities. The sufficient condition requires a sum no greater than one at each syntax state.

| syntax | current weighted sum (H.70) | current route | proposed weighted sum (H.76) | suggested codewords |
|---|---:|---|---:|---|
| `s` | 1 | passes | 1 | `dephase-and-continue=0`, `halt=1` |

Interpretation: The H.3 certificate check passes. The H.4 certificate check passes. For the original codewords, the local gain–cost sufficient condition in Eq. (H.70) passes.

## Multiblock rectangular process

Exercises direct-sum ordering, unequal block dimensions, rectangular Kraus maps, reference certificates and local gain–cost tests.

RCC paper map: H.1, H.2, H.3, H.4, H.6.

| check | observed outcome | expected outcome | key value |
|---|---|---|---:|
| H.1 realization | pass | pass | max error 0 |
| H.2 linear fixed point | pass | pass | rho(T) = 0.353553390593 |
| H.34 fixed-model domination | pass | pass | C* estimate = 1.07142857143 |
| H.3 Bellman–Choi | pass | pass | C <= 1.07142857154; candidate 1.07142857143; correction <= 1.08e-10 |
| H.4 reference potential | pass | pass | C <= 1.33333333347; candidate 1.33333333333; correction <= 1.34e-10 |
| H.6 gain–cost | fail (expected) | fail | s0: 2, s1: 1.5 |

### Numerical diagnostics

- H.1 was checked at action depths 1–8; the maximum spectral-norm difference was `0`.
- The partial sum through 16 transient continuations has output trace `0.857142835855`.
- The linear solve has condition number `2.541e+00` and residual `0`.
- The full transient-space spectral radius is below one; numerical assembly and solve errors are propagated to the output.
- H.34: fixed-model minimum estimated from Appendix-H Eq. (H.34).
- `multiblock minimum value-map certificate` has minimum PSD residual eigenvalue `0`.
- `multiblock rectangular reference-potential certificate` has minimum scalar Bellman margin `0`.

### Local gain–cost and prefix-code diagnostic (H.6)

Each sum weights the local reference gains by the codeword probabilities. The sufficient condition requires a sum no greater than one at each syntax state.

| syntax | current weighted sum (H.70) | current route | proposed weighted sum (H.76) | suggested codewords |
|---|---:|---|---:|---|
| `s0` | 2 | fails | 1 | `compress-and-continue=00`, `halt-from-s0=01` |
| `s1` | 1.5 | fails | 1 | `expand-and-continue=00`, `halt-from-s1=01` |

Interpretation: The H.3 certificate check passes. The H.4 certificate check passes. For the original codewords, the local gain–cost sufficient condition in Eq. (H.70) fails. The proposed prefix code (H.76) meets the local criterion for a separately re-encoded model.

## Dark nonhalting loop

Confirms that a valid nonhalting process keeps its least fixed-point meaning even when the linear inverse is unavailable.

RCC paper map: H.1, H.2, H.34.

| check | observed outcome | expected outcome | key value |
|---|---|---|---:|
| H.1 realization | pass | pass | max error 0 |
| H.2 linear fixed point | not applicable (expected) | not applicable | rho(T) = 1 |
| H.34 fixed-model domination | inconclusive (expected) | inconclusive | not evaluated |

### Numerical diagnostics

- H.1 was checked at action depths 1–8; the maximum spectral-norm difference was `0`.
- The partial sum through 16 transient continuations has output trace `0`.
- The full transient spectral radius lies at the linear-inverse boundary; the least fixed-point series remains the defining semantics.

Interpretation: The transient spectral radius is one. The partial sum records the terminating mass through the chosen depth. H.34 uses the complete least fixed-point semidensity.

## Appendix F executable witnesses

- F.3 whole-word rank decoder: all `781` words over a `Gamma=5` alphabet at lengths 0–4, including the empty word, with `0` round-trip failures.
- `Gamma=5` reference-balance error: `0`.
- Word-average errors for lengths 1–5: `0, 0, 0, 0, 0`.
- Partial program Kraft mass over lengths 0–5: `0.749214172363`.
- F.5 two-qubit witness: reset-pair balance error `0`, Bell-state generation error `0`, and purity `0.25 → 1.00`.
- Natural fixed-model `C>1`: approximately `1.398804068566732894`. The decimal enclosure has width `3.944E-31`.
- Global-reset fixed-size constants: n=1: 2, n=2: 4, n=3: 8, n=4: 16, n=5: 32, n=6: 64, n=7: 128, n=8: 256.

### Global-reset gain–cost diagnostic (H.6)

| model | current weighted sum (H.70) | current route | proposed weighted sum (H.76) | suggested halt length |
|---|---:|---|---:|---:|
| `global-reset-loop-n=1` | 1.5 | fails as expected | 1 | 2 |
| `global-reset-loop-n=2` | 2.5 | fails as expected | 1 | 3 |
| `global-reset-loop-n=3` | 4.5 | fails as expected | 1 | 4 |
| `global-reset-loop-n=4` | 8.5 | fails as expected | 1 | 5 |

## Scientific scope

Each domination constant belongs to the model in its table. Applying the circuit-cost lower bound also requires reference consistency and faithful transcription (`TC`). A bound for a family of models requires a uniform constant across that family.
