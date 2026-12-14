"""Binary64 state-side quantities, using global references and their partial traces."""

import math

import numpy as np

from .core import InputError

NORMALIZATION_TOLERANCE = 1e-9
REPAIR_BUDGET = 1e-9
CONDITION_LIMIT = 1e12
COMPARISON_TARGET_BITS = 1e-5


def prepare_ket(v):
    if np.any(np.abs(v.real) > 1 + NORMALIZATION_TOLERANCE) or np.any(
        np.abs(v.imag) > 1 + NORMALIZATION_TOLERANCE
    ):
        raise InputError("ket component exceeds the norm tolerance")
    norm2 = math.fsum(float(z.real) ** 2 + float(z.imag) ** 2 for z in v)
    if (
        not math.isfinite(norm2)
        or norm2 <= 0
        or abs(norm2 - 1) > NORMALIZATION_TOLERANCE
    ):
        raise InputError("ket norm outside explicit normalization tolerance")
    out = v / math.sqrt(norm2)
    return out, {
        "input_norm_squared": norm2,
        "normalization_applied": norm2 != 1,
        "vector_l2_change": float(np.linalg.norm(out - v)),
        "rounding": "binary64; no rigorous error enclosure",
    }


def prepare_density(rho, *, reference=False):
    anti = float(np.linalg.norm(rho - rho.conj().T, ord="fro"))
    if not math.isfinite(anti) or anti > REPAIR_BUDGET:
        raise InputError("Hermiticity defect exceeds explicit roundoff budget")
    a = (rho + rho.conj().T) / 2
    trace = float(np.trace(a).real)
    if (
        not math.isfinite(trace)
        or trace <= 0
        or abs(trace - 1) > NORMALIZATION_TOLERANCE
    ):
        raise InputError("density trace outside explicit normalization tolerance")
    a = a / trace
    vals, vecs = np.linalg.eigh(a)
    if vals[0] < -REPAIR_BUDGET:
        raise InputError("negative spectrum exceeds explicit roundoff budget")
    neg_mass = float(-vals[vals < 0].sum())
    # State-only cleanup is logged. Never floor/clip reference eigenvalues.
    if not reference and neg_mass:
        clean = np.maximum(vals, 0)
        clean /= clean.sum()
        out = (vecs * clean) @ vecs.conj().T
    else:
        clean, out = vals, a
    delta = float(np.abs(np.linalg.eigvalsh(out - (rho + rho.conj().T) / 2)).sum() / 2)
    if delta > REPAIR_BUDGET:
        raise InputError("effective density change exceeds explicit repair budget")
    diagnostics = {
        "input_trace": trace,
        "hermiticity_frobenius_defect": anti,
        "negative_eigenvalue_mass": neg_mass,
        "state_negative_eigenvalues_clipped": bool(neg_mass and not reference),
        "effective_change_trace_norm_half": delta,
        "reference_spectrum_clipped": False,
        "minimum_eigenvalue": float(vals[0]),
        "rounding": "binary64; no rigorous error enclosure",
    }
    return out, clean, diagnostics


def state_spectrum(rho):
    _, vals, diagnostics = prepare_density(rho)
    positive = vals[vals > 0]
    return float(-np.sum(positive * np.log2(positive))), float(vals[-1]), diagnostics


def reduce_ket(v, dims, axes):
    complement = [i for i in range(len(dims)) if i not in axes]
    d_a = math.prod(dims[i] for i in axes)
    m = v.reshape(dims).transpose(axes + complement).reshape(d_a, -1)
    return m @ m.conj().T


def divergence_resolved(value, error, dimension, minimum, *, archived=False):
    """Apply the dense calculator's precision screen after the identity check."""
    if error is None or not 0 < error <= COMPARISON_TARGET_BITS:
        return False
    if archived:
        return True
    if minimum <= 0:
        return False
    # Cancellation in the entropy difference and whitening can dominate a small signal.
    scale = 8 * math.ulp(1.0) * dimension * max(1, -math.log2(minimum))
    return value > max(scale, error)


class Reference:
    """Cache one numeric reference eigensystem; numerical adequacy, not proof."""

    def __init__(self, sigma):
        self.sigma, _, self.diagnostics = prepare_density(sigma, reference=True)
        self.vals, self.vecs = np.linalg.eigh(self.sigma)
        residual = float(
            np.linalg.norm(self.sigma @ self.vecs - self.vecs * self.vals, ord="fro")
        )
        guard = residual + 64 * np.finfo(float).eps * len(sigma) * float(
            np.linalg.norm(self.sigma, 2)
        )
        self.condition = (
            float(self.vals[-1] / self.vals[0]) if self.vals[0] > 0 else None
        )
        if self.condition is not None and not math.isfinite(self.condition):
            self.condition = None
        self.usable = bool(
            self.vals[0] > guard
            and self.condition is not None
            and self.condition <= CONDITION_LIMIT
        )
        self.diagnostics.update(
            {
                "eigendecomposition_residual_frobenius": residual,
                "positivity_roundoff_heuristic_guard": float(guard),
                "condition_estimate": self.condition,
                "condition_limit": CONDITION_LIMIT,
                "support_inference": "no exact support proof from floats",
            }
        )

        unit = 2 * math.ulp(1.0) / math.log(2)
        self.d_error = None if self.condition is None else unit * self.condition
        # Whitening also forms products with the inverse square root.
        self.max_error = None if self.d_error is None else 2 * self.d_error
        self.diagnostics.update(
            support_condition_limit=CONDITION_LIMIT,
            D_condition_limit=COMPARISON_TARGET_BITS / unit,
            Dmax_condition_limit=COMPARISON_TARGET_BITS / (2 * unit),
            D_roundoff_estimate_bits=self.d_error,
            Dmax_roundoff_estimate_bits=self.max_error,
            comparison_target_bits=COMPARISON_TARGET_BITS,
        )

    def charge(self):
        """Entropy is continuous up to the PSD boundary, unlike log(sigma)."""
        positive = self.vals[self.vals > 0]
        p = positive / positive.sum()
        charge = math.log2(len(self.vals)) + float(np.dot(p, np.log2(p)))
        # A nearby unit-trace PSD spectrum is used only for entropy. The
        # eigensolver guard estimates the spectral roundoff scale. For trace
        # distance t the entropy continuity modulus is h2(t)+t log2(d-1).
        n = len(self.vals)
        t = (
            self.diagnostics["negative_eigenvalue_mass"]
            + n * self.diagnostics["positivity_roundoff_heuristic_guard"]
            + self.diagnostics["effective_change_trace_norm_half"]
        )
        if n == 1 or t == 0:
            error = 0.0
        elif t >= 1 - 1 / n:
            error = math.log2(n)
        else:
            error = (
                t * math.log2(n - 1)
                - t * math.log2(t)
                - (1 - t) * math.log1p(-t) / math.log(2)
            )
        return min(math.log2(n), max(0.0, charge)), error

    def evaluate(self, state, *, pure, identical=False, archived=False):
        if state.shape[0] != self.sigma.shape[0]:
            raise InputError("state and reference dimensions differ")
        if identical:
            return {
                "status": "finite_numeric",
                "D_bits": 0.0,
                "Dmax_unsmoothed_bits": 0.0,
                "meaning": "Identical validated densities, including their common support.",
            }
        if not self.usable:
            return {
                "status": "numerical_unresolved",
                "D_bits": None,
                "Dmax_unsmoothed_bits": None,
                "reason": "reference support/conditioning not resolved by declared binary64 policy",
            }
        if pure:
            coeff = self.vecs.conj().T @ state
            probabilities = np.abs(coeff) ** 2
            d = float(-np.dot(probabilities, np.log2(self.vals)))
            dmax = float(np.log2(np.sum(probabilities / self.vals)))
        else:
            a, vals, _ = prepare_density(state)
            positive = vals[vals > 0]
            entropy = float(-np.sum(positive * np.log2(positive)))
            transformed = self.vecs.conj().T @ a @ self.vecs
            d = float(-entropy - np.dot(np.diag(transformed).real, np.log2(self.vals)))
            invroot = 1 / np.sqrt(self.vals)
            whitened = transformed * invroot[:, None] * invroot[None, :]
            dmax = float(
                np.log2(np.linalg.eigvalsh((whitened + whitened.conj().T) / 2)[-1])
            )
        resolved_d = divergence_resolved(
            d, self.d_error, len(self.vals), self.vals[0], archived=archived
        )
        resolved_max = divergence_resolved(
            dmax, self.max_error, len(self.vals), self.vals[0], archived=archived
        )
        return {
            "status": (
                "finite_numeric"
                if resolved_d and resolved_max
                else "partial_numeric"
                if resolved_d or resolved_max
                else "numerical_unresolved"
            ),
            "D_bits": d if resolved_d else None,
            "Dmax_unsmoothed_bits": dmax if resolved_max else None,
            "D_status": "finite_numeric" if resolved_d else "numerical_unresolved",
            "Dmax_status": "finite_numeric" if resolved_max else "numerical_unresolved",
            "meaning": "Relative entropy and unsmoothed max-relative entropy against the supplied reference, in bits.",
        }
