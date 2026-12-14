"""Check a specified classical channel's one-step envelope using exact rationals."""

from fractions import Fraction as F


def check_diagonal_action(columns, reference, multiplier):
    """Columns are output distributions indexed by the input basis state."""
    sigma = tuple(map(F, reference))
    n = len(sigma)
    if not 1 <= n <= 16 or min(sigma) < 0 or sum(sigma) != 1:
        raise ValueError("Supply a normalized reference of dimension 1 through 16")
    if len(columns) != n or any(len(col) != n for col in columns):
        raise ValueError("Each input basis state needs one output distribution")
    channel = [tuple(map(F, col)) for col in columns]
    if any(min(col) < 0 or sum(col) != 1 for col in channel):
        raise ValueError("Each column must be a probability distribution")
    factor = F(multiplier)
    if factor < 1:
        raise ValueError("A trace-preserving action needs a multiplier of at least one")
    image = [sum(p * col[i] for p, col in zip(sigma, channel)) for i in range(n)]
    return {
        "reference_image": list(map(str, image)),
        "violating_indices": [i for i in range(n) if image[i] > factor * sigma[i]],
    }


if __name__ == "__main__":
    import json

    reference = ["1/2", "1/2"]
    multiplier = 2
    result = check_diagonal_action([[1, 0], [1, 0]], reference, multiplier)
    print(
        json.dumps(
            {
                "action": "Reset either input to state 0",
                "reference": reference,
                "multiplier": multiplier,
                **result,
                "passed": not result["violating_indices"],
            }
        )
    )
