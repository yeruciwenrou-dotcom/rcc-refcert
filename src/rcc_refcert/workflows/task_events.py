"""Compile declared events against decoded, named measurement bits."""

from ..bounds.contracts import keys, text
from ..bounds.scalar import BudgetError, InputError
from .readouts import MAX_READOUT_BITS


def named_axes(axes):
    if not isinstance(axes, list) or not 1 <= len(axes) <= MAX_READOUT_BITS:
        raise InputError("event.axes: expected one to 1024 named bits")
    for axis in axes:
        text(axis, "event axis")
    if len(set(axes)) != len(axes):
        raise InputError("event.axes: repeated bit")
    return list(axes)


def _parity_threshold(masks, expected, minimum, width):
    """Evaluate the vector of parity violations eight input bits at a time."""
    # Each column says which conditions flip when one input bit changes.
    columns = [
        sum(1 << j for j, mask in enumerate(masks) if mask & (1 << i))
        for i in range(width)
    ]
    tables = []
    for i in range(0, width, 8):
        values = [0]
        for column in columns[i : i + 8]:
            values += [value ^ column for value in values]
        tables.append(values)
    allowance = len(masks) - minimum

    def matches(bits):
        violations = expected
        for table, byte in zip(tables, bits.to_bytes(len(tables), "little")):
            violations ^= table[byte]
        return violations.bit_count() <= allowance

    return matches


def compile_event(event, layout_axes):
    """Bind every named bit before evaluating any histogram outcomes."""
    positions = {axis: i for i, axis in enumerate(named_axes(layout_axes))}
    width = len(positions)
    clauses = 0

    def indices(axes):
        for axis in named_axes(axes):
            if axis not in positions:
                raise InputError(
                    f"event.axes: bit {axis!r} missing from bit_mapping.axes"
                )
        return tuple(positions[axis] for axis in axes)

    def compile_clause(clause, depth):
        nonlocal clauses
        clauses += 1
        if depth > 16 or clauses > 1024:
            raise BudgetError("event exceeds 16 nesting levels or 1024 conditions")
        if not isinstance(clause, dict):
            raise InputError("event: expected a named-bit condition")
        if "at_least" in clause:
            keys(clause, {"at_least", "of"}, "threshold event")
            minimum, children = clause["at_least"], clause["of"]
            if not isinstance(children, list) or not children:
                raise InputError("event.of: expected a nonempty list of conditions")
            if type(minimum) is not int or not 1 <= minimum <= len(children):
                raise InputError(
                    "event.at_least: expected an integer from 1 to the condition count"
                )
            predicates = [compile_clause(child, depth + 1) for child in children]
            if len(children) >= 8 and all("parity" in child for child in children):
                masks = [
                    sum(1 << (width - 1 - positions[a]) for a in child["axes"])
                    for child in children
                ]
                expected = sum(
                    1 << j
                    for j, child in enumerate(children)
                    if child["parity"] == "odd"
                )
                return _parity_threshold(masks, expected, minimum, width)
            return lambda bits: sum(test(bits) for test in predicates) >= minimum
        if "all_of" in clause:
            keys(clause, {"all_of"}, "all_of event")
            children = clause["all_of"]
            if not isinstance(children, list) or not children:
                raise InputError("event.all_of: expected a nonempty list of conditions")
            predicates = [compile_clause(child, depth + 1) for child in children]
            return lambda bits: all(test(bits) for test in predicates)
        if "bit" in clause:
            keys(clause, {"bit", "equals"}, "bit equality event")
            (index,) = indices([clause["bit"]])
            value = clause["equals"]
            if type(value) is not int or value not in (0, 1):
                raise InputError("event.equals: expected integer 0 or 1")
            mask = 1 << (width - 1 - index)
            return lambda value_bits: bool(value_bits & mask) == value
        if "parity" in clause:
            keys(clause, {"axes", "parity"}, "parity event")
            selected = indices(clause["axes"])
            if clause["parity"] not in ("even", "odd"):
                raise InputError("event.parity: expected even or odd")
            expected = int(clause["parity"] == "odd")
            mask = sum(1 << (width - 1 - i) for i in selected)
            return lambda bits: (bits & mask).bit_count() % 2 == expected
        keys(clause, {"axes", "accepted"}, "in_set event")
        selected = indices(clause["axes"])
        accepted = clause["accepted"]
        if (
            not isinstance(accepted, list)
            or not accepted
            or any(
                not isinstance(s, str) or len(s) != len(selected) or set(s) - {"0", "1"}
                for s in accepted
            )
        ):
            raise InputError("event.accepted: expected bitstrings matching event.axes")
        outcomes = set(accepted)
        if len(outcomes) != len(accepted):
            raise InputError("event.accepted: duplicate outcome")
        mask = sum(1 << (width - 1 - i) for i in selected)
        encoded = {
            sum(1 << (width - 1 - i) for i, bit in zip(selected, s) if bit == "1")
            for s in outcomes
        }
        return lambda bits: bits & mask in encoded

    predicate = compile_clause(event, 0)
    return lambda bits: predicate(int(bits, 2))
