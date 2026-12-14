"""Import per-task joint histograms for an event on named measurement bits."""

import csv
from collections.abc import Mapping, Sequence
from copy import deepcopy

from ..bounds.contracts import keys, text
from ..bounds.scalar import InputError, require_int
from .readouts import _decoder
from .task_definitions import load_task_definition
from .task_events import compile_event

_ARMS = ("target", "reference")
_REQUIRED = {"task_id", "arm", "bitstring", "count"}
_OPTIONAL = {"block", "pair_id", "stratum", "shots_expected", "measurement_basis"}


def _arm_tasks(data, arm, allow_missing_arm):
    if allow_missing_arm and isinstance(data, (Mapping, list, tuple)) and not data:
        return
    if isinstance(data, Mapping) and data:
        if all(isinstance(value, Mapping) for value in data.values()):
            for task_id, counts in data.items():
                yield arm, text(task_id, "task_id"), None, counts, {}
            return
        data = [data]
    if not isinstance(data, Sequence) or isinstance(data, (str, bytes)) or not data:
        raise InputError(f"{arm}: supply at least one task histogram")
    for index, counts in enumerate(data):
        yield arm, None, index, counts, {}


def _observations(tasks, bit_mapping, event, *, allow_missing_arm=False):
    keys(bit_mapping, {"registers", "axes"}, "bit_mapping")
    matches = compile_event(event, bit_mapping["axes"])
    decode = _decoder(bit_mapping)
    seen_ids = set()
    records = []
    present = set()
    for arm, task_id, index, raw, metadata in tasks:
        if task_id is not None:
            if task_id in seen_ids:
                raise InputError(f"task_id {task_id}: repeated task identity")
            seen_ids.add(task_id)
        if not isinstance(raw, Mapping) or not raw:
            raise InputError(f"{arm}: expected a nonempty joint histogram")
        counts = dict(raw)
        hits = total = 0
        for label, count in counts.items():
            count = require_int(count, "outcome count")
            total += count
            if matches(decode(label)):
                hits += count
        if not total or metadata.get("shots_expected", total) != total:
            raise InputError(
                f"{arm} {task_id or index}: check actual denominator and shots_expected"
            )
        records.append(
            {
                "arm": arm,
                "task_id": task_id,
                "local_index": index,
                "raw_counts": counts,
                "hits": hits,
                "shots": total,
                **metadata,
            }
        )
        present.add(arm)
    if not present or (not allow_missing_arm and present != set(_ARMS)):
        raise InputError("arm: supply both target and reference tasks")
    return {
        "bit_mapping": deepcopy(bit_mapping),
        "event": deepcopy(event),
        "tasks": records,
    }


def from_task_counts(
    target_counts,
    reference_counts,
    *,
    bit_mapping,
    event,
    defs_dir=None,
    base_dir=None,
    allow_missing_arm=False,
):
    """Read one histogram, a sequence, or a task-ID mapping per arm.

    Supply a named-bit condition, an event seed, or a JSON definition.
    Anonymous sequence entries retain an arm-local index, not a platform ID.
    """
    tasks = (
        task
        for arm, data in zip(_ARMS, (target_counts, reference_counts))
        for task in _arm_tasks(data, arm, allow_missing_arm)
    )
    event = load_task_definition("event", event, defs_dir=defs_dir, base_dir=base_dir)
    return _observations(tasks, bit_mapping, event, allow_missing_arm=allow_missing_arm)


def _natural_number(value, field):
    if not value or not value.isascii() or not value.isdecimal():
        raise InputError(f"{field}: expected an unsigned decimal integer")
    try:
        return int(value)
    except ValueError as error:
        raise InputError(f"{field}: integer too long") from error


def read_task_counts_csv(
    path, *, bit_mapping, event, defs_dir=None, base_dir=None, allow_missing_arm=False
):
    """Import a long CSV, retaining task IDs, observed denominators and grouping."""
    grouped = {arm: {} for arm in _ARMS}
    with open(path, newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        header = reader.fieldnames or []
        if (
            not _REQUIRED <= set(header)
            or set(header) - _REQUIRED - _OPTIONAL
            or len(header) != len(set(header))
        ):
            raise InputError(
                "CSV header: expected unique task_id,arm,bitstring,count and known optional columns"
            )
        for row in reader:
            if None in row or None in row.values():
                raise InputError(f"CSV row {reader.line_num}: wrong number of columns")
            arm = row["arm"]
            if arm not in grouped:
                raise InputError("arm: expected target or reference")
            task_id = text(row["task_id"], "task_id")
            metadata = {k: row[k] for k in _OPTIONAL.intersection(row) if row[k] != ""}
            if "shots_expected" in metadata:
                metadata["shots_expected"] = _natural_number(
                    metadata["shots_expected"], "shots_expected"
                )
            counts, first = grouped[arm].setdefault(task_id, ({}, metadata))
            if first != metadata:
                raise InputError(f"task_id {task_id}: inconsistent task metadata")
            bits = row["bitstring"]
            if bits in counts:
                raise InputError(f"task_id {task_id}: duplicate bitstring row")
            counts[bits] = _natural_number(row["count"], "count")
    tasks = (
        (arm, task_id, None, counts, meta)
        for arm in _ARMS
        for task_id, (counts, meta) in grouped[arm].items()
    )
    event = load_task_definition("event", event, defs_dir=defs_dir, base_dir=base_dir)
    return _observations(tasks, bit_mapping, event, allow_missing_arm=allow_missing_arm)


def _observation_fields(data):
    keys(data, {"tasks", "bit_mapping", "event"}, "observations")
    return data


def verify_task_observations(data, *, allow_missing_arm=False):
    """Recompute task readouts and check their identities before statistical use."""
    _observation_fields(data)
    rows = data["tasks"]
    if not isinstance(rows, list) or not rows:
        raise InputError("observations.tasks: expected a nonempty array")

    def inputs():
        local_ids = set()
        for row in rows:
            keys(
                row,
                {"arm", "task_id", "local_index", "raw_counts", "hits", "shots"},
                "observation",
                _OPTIONAL,
            )
            arm, tid, index = row["arm"], row["task_id"], row["local_index"]
            if arm not in _ARMS:
                raise InputError("observation.arm: expected target or reference")
            if tid is None:
                if type(index) is not int or index < 0 or (arm, index) in local_ids:
                    raise InputError("local_index: invalid or repeated task")
                local_ids.add((arm, index))
            else:
                text(tid, "task_id")
                if index is not None:
                    raise InputError(
                        "task_id and local_index cannot both specify the identity"
                    )
            if type(row["hits"]) is not int or type(row["shots"]) is not int:
                raise InputError("hits and shots must be integers")
            metadata = {k: row[k] for k in _OPTIONAL.intersection(row)}
            if (
                "shots_expected" in metadata
                and type(metadata["shots_expected"]) is not int
            ):
                raise InputError("shots_expected must be an integer")
            yield arm, tid, index, row["raw_counts"], metadata

    checked = _observations(
        inputs(),
        data["bit_mapping"],
        data["event"],
        allow_missing_arm=allow_missing_arm,
    )
    if checked["tasks"] != rows:
        raise InputError(
            "observation hits or shots disagree with raw_counts under the declared event and mapping"
        )
    return checked
