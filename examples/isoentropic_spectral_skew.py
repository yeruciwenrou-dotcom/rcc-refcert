"""Two three-qubit states with entropy two bits and optimal reset costs one and two."""

from fractions import Fraction as F

from rcc_refcert.workflows import analyze_windows, diagonal_series_request


def run():
    print(
        "The three-qubit register starts in I/8. Unital channels are free. Each single-qubit pure reset costs one slot on its path."
    )
    # One reset leaves four equal populations. Two resets leave two equal
    # populations. Move the second population to each of four sites with
    # probability 1/4; each permutation is a free unital operation.
    flat = [F(1, 4)] * 4 + [F(0)] * 4
    branches = [
        [F(1, 2)] + [F(j == i, 2) for j in range(4)] + [F(0)] * 3 for i in range(4)
    ]
    skew = [sum(column) / 4 for column in zip(*branches)]
    request = diagonal_series_request(
        [[int(8 * p) for p in row] for row in (flat, skew)],
        [0, 1],
        reference_weights=[1] * 8,
        dims=[2] * 3,
        labels=["a", "b", "c"],
        windows=[],
        partition=None,
        g_bits=1,
        source="One reset; two resets and four equally weighted permutations",
        reference_source="Uniform three-qubit register",
        scale_source="Uniform state scale, 1 bit per slot",
    )
    comparison = analyze_windows(request)
    for frame, (label, spectrum, rank, excluded) in zip(
        comparison["frames"],
        [
            ("Flat spectrum (1/4 x 4)", flat, 4, 0),
            ("Skewed spectrum (1/2, 1/8 x 4)", skew, 1, 1),
        ],
    ):
        entropy = comparison["unique_states"][frame["state"]]["global"]["entropy_bits"]
        margin = sum(spectrum[:rank]) - F(1, 20) - (2**excluded) * F(rank, 8)
        assert margin > 0 and entropy == 2
        cost = excluded + 1
        excluded_scheme = (
            "every zero-reset preparation"
            if excluded == 0
            else "every preparation using at most one paid pure reset on each branch"
        )
        print(
            f"{label}: entropy {entropy:g} bits. The rank-{rank} event excludes {excluded_scheme} "
            f"with margin {margin} at trace tolerance 1/20. "
            f"Optimal cost: {cost} paid {'reset' if cost == 1 else 'resets'}."
        )


if __name__ == "__main__":
    run()
