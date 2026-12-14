"""Exact identities for normalized binary64 inputs and their partial traces."""

from functools import cached_property
from math import prod

import numpy as np

from .windows import reduced_matrix


def _integer_parts(values):
    # Every finite binary64 entry is a dyadic rational. Drop one common
    # denominator; normalization by the trace (or squared norm) cancels it.
    real, imag = values.real, values.imag
    denominator = max(
        float(x).as_integer_ratio()[1] for data in (real, imag) for x in data.flat
    )

    def integers(data):
        out = np.empty(data.shape, dtype=object)
        for i, x in enumerate(data.flat):
            a, b = float(x).as_integer_ratio()
            out.flat[i] = a * (denominator // b)
        return out

    return integers(real), integers(imag)


def _positive_semidefinite(real, imag):
    # The real representation preserves positivity. Bareiss elimination uses
    # integer arithmetic and exact division by the previous nonzero pivot.
    block = np.block([[real, -imag], [imag, real]]) if imag.any() else real
    rows = block.tolist()
    previous = 1
    remaining_updates = 4_000_000
    for k, row in enumerate(rows):
        pivot = row[k]
        if pivot < 0 or (pivot == 0 and any(row[k + 1 :])):
            return False
        if not pivot:
            continue
        # A large, nearly singular dense input can generate huge minors.
        # Leave its support unresolved if the exact proof exceeds this budget.
        if pivot.bit_length() > 16384:
            return False
        size = len(rows) - k - 1
        remaining_updates -= size * (size + 1) // 2
        if remaining_updates < 0:
            return False
        for i in range(k + 1, len(rows)):
            col = row[i]
            dest = rows[i]
            for j in range(i, len(rows)):
                dest[j] = (pivot * dest[j] - col * row[j]) // previous
        previous = pivot
    return True


class ExactState:
    """Compute equality evidence lazily, only for plausible identity candidates."""

    def __init__(self, raw, dims, reference=None):
        self.raw = raw
        self.dims = dims
        self.reference = reference

    @cached_property
    def parts(self):
        return _integer_parts(self.raw)

    @cached_property
    def valid(self):
        if self.raw.ndim == 1:
            return True  # prepare_ket already checked its norm.
        if not np.array_equal(self.raw, self.raw.conj().T):
            return False
        diag = self.raw.diagonal().real
        if np.any(diag < 0) or np.any(self.raw[diag == 0]):
            return False
        if np.count_nonzero(self.raw) == np.count_nonzero(diag):
            return True
        if self.reference is not None and (
            self.reference.vals[0]
            > self.reference.diagnostics["positivity_roundoff_heuristic_guard"]
        ):
            return True
        # Zero diagonal rows are exactly zero at this point; their number
        # cannot change the answer for a low-rank state in a larger register.
        active = np.ix_(diag > 0, diag > 0)
        real, imag = self.parts
        return _positive_semidefinite(real[active], imag[active])

    @cached_property
    def diagonal_weights(self):
        """Integer populations for a ket or an exactly diagonal density."""
        if self.raw.ndim == 1:
            real, imag = self.parts
            return (real * real + imag * imag).tolist()
        d = self.raw.diagonal()
        if np.count_nonzero(self.raw) != np.count_nonzero(d) or not self.valid:
            return None
        return _integer_parts(d)[0].tolist()

    def marginal(self, region):
        real, imag = self.parts
        if self.raw.ndim == 2:
            return tuple(
                reduced_matrix(part, self.dims, region) for part in (real, imag)
            )
        order = (*region, *(i for i in range(len(self.dims)) if i not in region))
        rows = prod(self.dims[i] for i in region)
        a, b = (
            part.reshape(self.dims).transpose(order).reshape(rows, -1)
            for part in (real, imag)
        )
        return a @ a.T + b @ b.T, b @ a.T - a @ b.T


def same_marginal(target, reference, region, approximate, ref, *, ket):
    if not region:
        # The empty marginal of every normalized state is the scalar one.
        return reference.valid and target.valid
    if ket:
        if len(approximate) > 1 and ref.usable:
            return False  # A pure density cannot equal a full-rank reference.
        approximate = np.outer(approximate, approximate.conj())
    # Filtering on floats only avoids expensive comparisons. Acceptance uses
    # both exact marginals, including the input traces, and validated states.
    if not np.allclose(approximate, ref.sigma, atol=2e-9, rtol=0):
        return False
    a, b = target.marginal(region)
    c, d = reference.marginal(region)
    tr_a, tr_c = a.trace(), c.trace()
    return (
        np.array_equal(a * tr_c, c * tr_a)
        and np.array_equal(b * tr_c, d * tr_a)
        and reference.valid
        and target.valid
    )
