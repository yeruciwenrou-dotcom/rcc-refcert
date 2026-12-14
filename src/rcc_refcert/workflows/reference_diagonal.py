"""Diagonal probabilities with exact support and binary64 entropy values."""

import math
from decimal import Context, Decimal
from fractions import Fraction
from functools import lru_cache
from itertools import combinations

import numpy as np

from .core import InputError, keys

REVISION = 11
_PRECISIONS = (32, 80, 160, 320, 640)


def weights_object(values, dimension):
    if not isinstance(values, (list, tuple)) or len(values) != dimension:
        raise InputError("diagonal weights: supply one integer per basis state")
    if any(type(v) is not int or v < 0 or v.bit_length() > 256 for v in values):
        raise InputError(
            "diagonal weights must be nonnegative integers of at most 256 bits"
        )
    if not any(values):
        raise InputError("diagonal weights must have positive total")
    return {"weights": list(values)}


def unpack_weights(obj, dimension):
    keys(obj, {"weights"}, name="diagonal object")
    return weights_object(obj["weights"], dimension)["weights"]


def marginal(weights, dims, region):
    axes = tuple(i for i in range(len(dims)) if i not in region)
    table = np.asarray(weights, dtype=object).reshape(dims)
    return np.asarray(table.sum(axis=axes), dtype=object).reshape(-1).tolist()


def partition_information(weights, dims, left, right, *, revision=REVISION):
    """KL to the product of marginals in the specified tensor order."""
    joint = np.asarray(weights, dtype=object).reshape(dims).transpose((*left, *right))
    table = joint.reshape(math.prod(dims[i] for i in left), -1)
    rows = table.sum(axis=1).tolist()
    cols = table.sum(axis=0).tolist()
    # Products here are derived weights, potentially wider than the inputs.
    product = [x * y for x in rows for y in cols]
    return compare_weights(joint.reshape(-1).tolist(), product, revision=revision)[
        "D_bits"
    ]


def entropy(weights):
    total = sum(weights)
    return -math.fsum((x / total) * math.log2(x / total) for x in weights if x)


def _kl_term(ratio):
    """Compute r log(r) - r + 1 without cancellation near r = 1."""
    if not ratio:
        return 1.0
    u = float(ratio - 1)
    if abs(u) >= 0.125:
        return float(ratio) * math.log(float(ratio)) - u
    # u²/2 - u³/6 + u⁴/12 ... . Scaling before the square is unnecessary
    # here: the contribution in nats is multiplied by a probability <= 1.
    term = u * u / 2
    total = term
    k = 2
    while term:
        term *= -u * (k - 1) / (k + 1)
        updated = total + term
        if updated == total:
            break
        total = updated
        k += 1
    return total


def _legacy_term(mass, ratio):
    if ratio > 2**512:
        # A tiny shared outcome can have an unrepresentable joint/product
        # ratio. Form its weighted contribution before conversion to float.
        log_ratio = math.log(ratio.numerator) - math.log(ratio.denominator)
        return float(mass * ratio) * (log_ratio - 1) + float(mass)
    return float(mass) * _kl_term(ratio)


# Work in units of 2**-512 nats so a correctly representable sum is
# rounded in bits only after adding the nonnegative contributions.
_SCALE = 1 << 512


def rational_entropy(probabilities):
    """Keep positive tails in the sum even when a probability rounds to zero."""

    def term(p):
        if p > Fraction(1, 2):
            missing = 1 - p
            if missing < Fraction(1, 1 << 64):
                return float(missing * _SCALE) / math.log(2)
            log_p = math.log1p(-float(missing)) / math.log(2)
        else:
            log_p = math.log2(p.numerator) - math.log2(p.denominator)
        return -float(p * _SCALE) * log_p

    return math.ldexp(math.fsum(term(p) for p in probabilities if p), -512)


def _scaled_term(mass, ratio):
    scaled = mass * _SCALE
    if ratio < Fraction(1, 1 << 64):
        # 0 <= r(1 - log r) < 3e-18. The kernel rounds to one even
        # for positive rationals that would round to zero before log.
        return float(scaled)
    if ratio > 2**128:
        # Form the target mass exactly. Splitting off the binary exponent
        # also avoids subtracting logs of two very large integers.
        exponent = ratio.numerator.bit_length() - ratio.denominator.bit_length()
        log_ratio = exponent * math.log(2) + math.log(float(ratio / (1 << exponent)))
        return float(scaled * ratio) * (log_ratio - 1) + float(scaled)
    u = ratio - 1
    if abs(u) < Fraction(1, 1 << 128):
        # Higher terms are smaller than binary64 precision relative to u²/2.
        return float(scaled * u * u / 2)
    return float(scaled) * _kl_term(ratio)


def compare_weights(target, reference, *, archived=False, revision=REVISION):
    """Resolve support before taking a logarithm or performing any rounding."""
    if any(p and not q for p, q in zip(target, reference)):
        return {
            "status": "positive_infinity",
            "D_bits": None,
            "Dmax_unsmoothed_bits": None,
            "reason": "positive exact target mass outside the exact reference support",
        }
    p_total, q_total = sum(target), sum(reference)
    if not archived:
        ratios = [
            (q, Fraction(p * q_total, q * p_total))
            for p, q in zip(target, reference)
            if q
        ]
        largest = max(r for _, r in ratios)
        kernel = _scaled_term if revision >= 11 else _legacy_term
        d = math.fsum(kernel(Fraction(q, q_total), r) for q, r in ratios) / math.log(2)
        if revision >= 11:
            d = math.ldexp(d, -512)
        maximum = (
            math.log2(largest.numerator) - math.log2(largest.denominator)
            if largest > 2**512
            else math.log1p(float(largest - 1)) / math.log(2)
        )
        resolved = largest == 1 or d > 0
        return {
            "status": "finite_numeric" if resolved else "partial_numeric",
            "D_bits": d if resolved else None,
            "Dmax_unsmoothed_bits": maximum,
            "meaning": "exact diagonal support; logarithms evaluated in binary64",
        }
    # Reproduce the recorded calculation for archives written by revision 5.
    ratios = [
        (p, Fraction(p * q_total, q * p_total)) for p, q in zip(target, reference) if p
    ]
    return {
        "status": "finite_numeric",
        "D_bits": math.fsum((p / p_total) * math.log2(ratio) for p, ratio in ratios),
        "Dmax_unsmoothed_bits": math.log2(max(ratio for _, ratio in ratios)),
        "meaning": "exact diagonal support; logarithms evaluated in binary64",
    }


def legacy_transfer_defect(target, reference):
    """Replay the binary64 calculation recorded in diagonal revision 7."""
    n, m = sum(target), sum(reference)
    terms = []
    for p, q in zip(target, reference):
        if not q:
            if p:
                return None
            continue
        delta = Fraction(p * m - q * n, n * m)
        if delta:
            ratio = Fraction(len(target) * q, m)
            log_ratio = (
                math.log1p(float(ratio - 1)) / math.log(2)
                if abs(ratio - 1) < Fraction(1, 2)
                else math.log2(ratio)
            )
            terms.append(float(delta) * log_ratio)
    return math.fsum(terms)


def _add_power(terms, base, power):
    if base > 1 and power:
        total = terms.get(base, 0) + power
        if total:
            terms[base] = total
        else:
            terms.pop(base)


def _cancel_factors(terms):
    """Split shared factors in products with opposite exponents, without factoring.

    Only called on a possible zero. Bound the GCD work on large inputs. Leaving
    a relation unsimplified is safe: it still has to pass the interval test.
    """
    remaining = 4096
    while terms and remaining:
        for a, b in combinations(tuple(terms), 2):
            remaining -= 1
            if (terms[a] > 0) != (terms[b] > 0):
                common = math.gcd(a, b)
                if common > 1:
                    x, y = terms.pop(a), terms.pop(b)
                    _add_power(terms, a // common, x)
                    _add_power(terms, b // common, y)
                    _add_power(terms, common, x + y)
                    break
            if not remaining:
                return
        else:
            return


@lru_cache(maxsize=4096)
def _ln_bounds(base, precision):
    """Integer enclosure of 10**precision * ln(base) for an integer base > 1."""
    # Decimal.ln is correctly rounded. Its two neighbors bracket the real
    # logarithm. All subsequent scaling, addition and cancellation are exact.
    ctx = Context(prec=precision)
    mid = ctx.ln(Decimal(base))
    a, b = ctx.next_minus(mid).as_integer_ratio()
    c, d = ctx.next_plus(mid).as_integer_ratio()
    scale = 10**precision
    return a * scale // b, -(-c * scale // d)


def transfer_defect(target, reference):
    """Enclose the signed defect for integer weights. Never round a sign to zero."""
    n, m = sum(target), sum(reference)
    # Sum (p*m - q*n) = 0, so the common normalizer and GCD disappear.
    common = math.gcd(*reference)
    terms = {}
    for p, q in zip(target, reference):
        if not q and p:
            return None
        _add_power(terms, q // common, p * m - q * n)
    if not terms:
        return 0.0

    # A rational log2 sum can sit exactly on a binary64 rounding midpoint.
    if all(base & (base - 1) == 0 for base in terms):
        power = sum((base.bit_length() - 1) * c for base, c in terms.items())
        value = power / (n * m)
        return value if value or not power else None

    for i, precision in enumerate(_PRECISIONS):
        lo = hi = 0
        for base, coefficient in terms.items():
            lower, upper = _ln_bounds(base, precision)
            if coefficient < 0:
                lower, upper = upper, lower
            lo += coefficient * lower
            hi += coefficient * upper
        if lo <= 0 <= hi:
            if i == 0:
                _cancel_factors(terms)
                if not terms:
                    return 0.0
            continue
        sign = 1 if lo > 0 else -1
        if sign < 0:
            lo, hi = -hi, -lo
        lower, upper = _ln_bounds(2, precision)
        # Report a resolved value only if the entire interval rounds to it.
        left = lo / (n * m * upper)
        right = hi / (n * m * lower)
        if left == right and left > 0:
            return sign * left
    return None


def flat_support_bits(weights):
    """An exactly uniform distribution on 2**k occupied states has entropy k."""
    occupied = [n for n in weights if n]
    rank = len(occupied)
    if rank & (rank - 1) or any(n != occupied[0] for n in occupied):
        return None
    return rank.bit_length() - 1


def analytic_allocation(target, reference, covered):
    """Integer-bit allocation on nested flat supports of power-of-two size."""
    dimension = len(target)
    if not covered or dimension & (dimension - 1):
        return None
    target_entropy = flat_support_bits(target)
    reference_entropy = flat_support_bits(reference)
    if target_entropy is None or reference_entropy is None:
        return None
    full = dimension.bit_length() - 1
    return {
        "derivation": "uniform on nested supports of power-of-two ranks",
        "target_entropy_bits": target_entropy,
        "uniform_D_bits": full - target_entropy,
        "supplied_D_bits": reference_entropy - target_entropy,
        "reference_charge_bits": full - reference_entropy,
        "transfer_defect_bits": 0,
    }
