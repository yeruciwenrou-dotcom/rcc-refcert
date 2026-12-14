import pytest

from rcc_refcert.bounds.scalar import InputError
from rcc_refcert.workflows import from_task_counts, read_task_counts_csv

LAYOUT = {
    "registers": [{"name": "c", "bits_lsb_first": ["a", "b"]}],
    "axes": ["a", "b"],
}
EVENT = {"axes": ["a", "b"], "accepted": ["10"]}
CSV = """task_id,arm,bitstring,count
00017,target,01,7
00017,target,10,1
9007199254740993,target,01,2
9007199254740993,target,10,2
00029,reference,01,1
00029,reference,10,5
"""


def test_csv_matches_named_histograms(tmp_path):
    path = tmp_path / "counts.csv"
    path.write_text(CSV)
    params = {"bit_mapping": LAYOUT, "event": EVENT}
    observed = read_task_counts_csv(path, **params)
    native = from_task_counts(
        {"00017": {"01": 7, "10": 1}, "9007199254740993": {"01": 2, "10": 2}},
        {"00029": {"01": 1, "10": 5}},
        **params,
    )
    assert observed == native
    assert [(r["task_id"], r["hits"], r["shots"]) for r in observed["tasks"]] == [
        ("00017", 7, 8),
        ("9007199254740993", 2, 4),
        ("00029", 1, 6),
    ]
    assert "event_selection_mode" not in observed


def test_raw_and_anonymous_tasks_use_named_event_order():
    args = ([{"01": 7, "10": 1}, {"01": 2, "10": 2}], {"01": 1, "10": 5})
    result = from_task_counts(
        *args, bit_mapping=LAYOUT, event={"axes": ["b", "a"], "accepted": ["10"]}
    )
    assert [(r["task_id"], r["local_index"], r["hits"]) for r in result["tasks"]] == [
        (None, 0, 1),
        (None, 1, 2),
        (None, 0, 5),
    ]
    equivalent = from_task_counts(
        [{"10": 7, "01": 1}, {"10": 2, "01": 2}],
        {"10": 1, "01": 5},
        bit_mapping={
            "registers": [{"name": "c", "bits_lsb_first": ["b", "a"]}],
            "axes": ["a", "b"],
        },
        event=EVENT,
    )
    assert [r["hits"] for r in equivalent["tasks"]] == [7, 2, 1]


@pytest.mark.parametrize(
    "extra,error",
    [
        ("00017,target,01,7", "duplicate"),
        ("00017,reference,00,1", "repeated task"),
        ("other,target,00,-1", "count"),
        ("other,target,0,1", "width"),
        ("other,target,00,0", "denominator"),
    ],
)
def test_csv_rejects_ambiguous_inputs(tmp_path, extra, error):
    path = tmp_path / "counts.csv"
    path.write_text(CSV + extra + "\n")
    with pytest.raises(InputError, match=error):
        read_task_counts_csv(path, bit_mapping=LAYOUT, event=EVENT)


def test_optional_fields_and_subsets(tmp_path):
    path = tmp_path / "pairs.csv"
    path.write_text(
        "task_id,arm,bitstring,count,shots_expected,pair_id\na,target,01,3,3,P\nb,reference,10,4,4,P\n"
    )
    result = read_task_counts_csv(
        path, bit_mapping=LAYOUT, event={"axes": ["a"], "accepted": ["1"]}
    )
    assert [
        (r["hits"], r["shots_expected"], r["pair_id"]) for r in result["tasks"]
    ] == [(3, 3, "P"), (0, 4, "P")]
    path.write_text(path.read_text().replace("3,3,P", "3,4,P"))
    with pytest.raises(InputError, match="shots_expected"):
        read_task_counts_csv(path, bit_mapping=LAYOUT, event=EVENT)


def test_combined_events_use_named_joint_bits():
    from itertools import product

    from rcc_refcert.workflows import load_task_definition

    axes = ["c" + str(i) for i in range(6)]
    layout = {"registers": [{"name": "c", "bits_lsb_first": axes}], "axes": axes}
    groups = [axes[:3], axes[2:5], axes[4:]]
    seed = {"use": "builtin:even_parity_chain", "parameters": {"groups": groups}}
    strings = ["".join(bits) for bits in product("01", repeat=6)]
    # Independent frozen truth table in logical order; platform counts display c5 first.
    expected = {
        "000000",
        "000111",
        "011011",
        "011100",
        "101011",
        "101100",
        "110000",
        "110111",
    }
    histograms = {s: {s[::-1]: 1} for s in strings}
    obs = from_task_counts(
        histograms, {"r": {"000000": 1}}, bit_mapping=layout, event=seed
    )
    assert {
        r["task_id"] for r in obs["tasks"] if r["arm"] == "target" and r["hits"]
    } == expected
    intersection = {
        "all_of": [
            {"bit": "c0", "equals": 1},
            {"axes": ["c2", "c5"], "parity": "odd"},
            {"axes": ["c1", "c0"], "accepted": ["01"]},
        ]
    }
    sub = from_task_counts(
        histograms, {"r": {"000000": 1}}, bit_mapping=layout, event=intersection
    )
    assert {
        r["task_id"] for r in sub["tasks"] if r["arm"] == "target" and r["hits"]
    } == {s for s in strings if s[:2] == "10" and s[2] != s[5]}
    assert load_task_definition(
        "event", {"use": "builtin:ghz_z_support", "parameters": {"axes": axes}}
    )["accepted"] == ["000000", "111111"]


@pytest.mark.parametrize(
    "event",
    [
        {"all_of": []},
        {"axes": ["a", "a"], "parity": "odd"},
        {"all_of": [{"bit": "a", "equals": False}]},
        {"bit": "missing", "equals": 0},
        {"axes": ["a"], "parity": 0},
        {"all_of": [{"axes": ["a"], "accepted": ["10"]}]},
        {
            "use": "builtin:exact_bitstring",
            "parameters": {"axes": ["a"], "bitstring": "0x"},
        },
    ],
)
def test_invalid_events_do_not_drop_clauses(event):
    with pytest.raises(InputError):
        from_task_counts({"00": 1}, {"11": 1}, bit_mapping=LAYOUT, event=event)


def test_sparse_width_and_inclusive_threshold_against_register_order():
    axes = [f"b{i}" for i in range(1024)]
    single = {"axes": axes, "registers": [{"name": "all", "bits_lsb_first": axes}]}
    split = {
        "axes": axes,
        "registers": [
            {"name": "low", "bits_lsb_first": axes[:512]},
            {"name": "high", "bits_lsb_first": axes[512:]},
        ],
    }
    event = {
        "at_least": 2,
        "of": [{"bit": a, "equals": 1} for a in (axes[0], axes[512], axes[-1])],
    }
    for word, expected in ((1, 0), (1 + (1 << 512), 7), (1 + (1 << 1023), 7)):
        bits = format(word, "01024b")
        for layout, key in ((single, bits), (split, bits[512:] + " " + bits[:512])):
            obs = from_task_counts({key: 7}, {key: 7}, bit_mapping=layout, event=event)
            assert [(t["hits"], t["shots"]) for t in obs["tasks"]] == [
                (expected, 7)
            ] * 2
    oversized = axes + ["overflow"]
    with pytest.raises(InputError):
        from_task_counts(
            {"0" * 1025: 1},
            {"0" * 1025: 1},
            bit_mapping={
                "axes": oversized,
                "registers": [{"name": "c", "bits_lsb_first": oversized}],
            },
            event=event,
        )


@pytest.mark.parametrize("value", [0, -1, 2, True, 1.5])
def test_threshold_requires_a_valid_integer(value):
    from rcc_refcert.workflows.task_events import compile_event

    with pytest.raises(InputError):
        compile_event({"at_least": value, "of": [{"bit": "x", "equals": 1}]}, ["x"])


def test_threshold_recursion_and_total_size_are_bounded():
    from rcc_refcert.bounds.scalar import BudgetError
    from rcc_refcert.workflows.task_events import compile_event

    leaf = {"bit": "x", "equals": 1}
    with pytest.raises(BudgetError):
        compile_event({"at_least": 1, "of": [leaf] * 1024}, ["x"])
    nested = leaf
    for _ in range(17):
        nested = {"at_least": 1, "of": [nested]}
    with pytest.raises(BudgetError):
        compile_event(nested, ["x"])


def test_compiled_mixed_parity_threshold_at_byte_boundaries():
    from random import Random

    from rcc_refcert.workflows.task_events import compile_event

    rng = Random(119)
    for width in (9, 64, 104, 129):
        axes = [str(i) for i in range(width)]
        groups = [rng.sample(range(width), 5) for _ in range(18)]
        clauses = [
            {"axes": [axes[i] for i in group], "parity": "odd" if j % 2 else "even"}
            for j, group in enumerate(groups)
        ]
        test = compile_event({"at_least": 9, "of": clauses}, axes)
        for _ in range(100):
            bits = format(rng.getrandbits(width), f"0{width}b")
            matches = sum(
                sum(int(bits[i]) for i in group) % 2 == j % 2
                for j, group in enumerate(groups)
            )
            assert test(bits) == (matches >= 9)
