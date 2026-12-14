"""Decode Hensen et al.'s event-ready trials from the original 4TU data.zip."""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from rcc_refcert.workflows import import_readout

ARCHIVE_SHA256 = "c28eb0f075759aef620a0b2e00a70fd675ce712bc8214d11c103f5a3d29492c0"
TABLE_SHA256 = "5a6b1853554ad508d35c795415d64922ed9e5bc0469f6052ad222486ad3566ff"
CHANNEL_START = (5426350, 5425700)


def decode_trials(rows):
    settings = defaultdict(list)
    stages = Counter()
    for row in rows:
        _, _, t1, c1, t2, c2, a, b, _, _, ro_a, ro_b, ea, eb, ia, ib = map(int, row[1:])
        stages["candidates"] += 1
        if {c1, c2} != {0, 1}:
            continue
        if not (
            0 <= t1 - CHANNEL_START[c1] < 52450
            and 0 <= t2 - CHANNEL_START[c2] - 250000 < 52450
        ):
            continue
        stages["event_ready"] += 1
        if not (ia == 0 or ia > 250) or not (ib == 0 or ib > 250) or (ea, eb) != (0, 0):
            continue
        if a not in (0, 1) or b not in (0, 1):
            raise ValueError("Unknown qualified setting")
        click_a = int(10620 < ro_a <= 14320)
        click_b = int(10620 < ro_b <= 14320)
        settings[a, b].append(f"{click_a} {click_b}")
        stages["trials"] += 1
    layout = {
        "axes": ["A", "B"],
        "registers": [{"name": axis, "bits_lsb_first": [axis]} for axis in ("A", "B")],
    }
    groups = []
    score = Fraction(0)
    for (a, b), records in sorted(settings.items()):
        obs = import_readout(records, layout)
        counts, n = obs["counts"], obs["samples"]
        equal = counts.get("00", 0) + counts.get("11", 0)
        wins = n - equal if (a, b) == (1, 1) else equal
        score += Fraction(2 * wins - n, n)
        groups.append({"setting": [a, b], "trials": n, "counts": counts, "wins": wins})
    return {
        "stages": dict(stages),
        "settings": groups,
        "wins": sum(g["wins"] for g in groups),
        "both_no_click": sum(g["counts"].get("00", 0) for g in groups),
        "CHSH_S": float(score),
    }


def run(archive):
    if sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Expected the original 2015 4TU data.zip; SHA-256 differs")
    with ZipFile(archive) as source:
        raw = source.read("bell_open_data.txt")
    if sha256(raw).hexdigest() != TABLE_SHA256:
        raise ValueError("bell_open_data.txt SHA-256 differs")
    result = decode_trials(csv.reader(io.StringIO(raw.decode("ascii"))))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "archive",
        type=Path,
        help="data.zip from DOI 10.4121/uuid:6e19e9b2-4a2d-40b5-8dd3-a660bf3c0a31",
    )
    run(parser.parse_args().archive)
