"""Compare recorded and fresh local eigensolver diagnostics at a spectrum boundary."""

import math
from copy import deepcopy


def _estimate_matches(diag, key, factor):
    condition = diag["condition_estimate"]
    expected = (
        None if condition is None else factor * math.ulp(1.0) / math.log(2) * condition
    )
    return diag[key] == expected


def _reconcile_diagnostics(stored, fresh):
    if stored.keys() != fresh.keys() or "minimum_eigenvalue" not in stored:
        return
    # A sign change of a numerical zero may change the repair log. Keep both
    # raw logs in the receipt; the state quantities and support are compared.
    for diag in (stored, fresh):
        if not all(
            type(diag[k]) is float
            for k in (
                "minimum_eigenvalue",
                "negative_eigenvalue_mass",
                "effective_change_trace_norm_half",
            )
        ):
            return
    # Reference spectra are never clipped.
    if "condition_estimate" not in stored and all(
        abs(d["minimum_eigenvalue"]) <= 1e-12
        and 0 <= d["negative_eigenvalue_mass"] <= 1e-12
        and 0 <= d["effective_change_trace_norm_half"] <= 1e-12
        and type(d["state_negative_eigenvalues_clipped"]) is bool
        and d["state_negative_eigenvalues_clipped"]
        == (d["negative_eigenvalue_mass"] > 0)
        for d in (stored, fresh)
    ):
        stored["state_negative_eigenvalues_clipped"] = fresh[
            "state_negative_eigenvalues_clipped"
        ]
    if "condition_estimate" in stored:

        def reciprocal(d):
            c = d["condition_estimate"]
            if c is None and d["minimum_eigenvalue"] <= 0:
                return 0.0
            if type(c) is float and c >= 1 and d["minimum_eigenvalue"] > 0:
                return 1 / c
            return math.inf

        # Inverse condition is dimensionless, bounded and continuous at rank loss.
        a, b = reciprocal(stored), reciprocal(fresh)
        if math.isfinite(a) and math.isfinite(b) and abs(a - b) <= 8e-15:
            # These two diagnostics are deterministic functions of the condition.
            # Check both records before reconciling platform-dependent estimates.
            for key, factor in (
                ("D_roundoff_estimate_bits", 2),
                ("Dmax_roundoff_estimate_bits", 4),
            ):
                if key in stored and all(
                    _estimate_matches(d, key, factor) for d in (stored, fresh)
                ):
                    stored[key] = fresh[key]
            stored["condition_estimate"] = fresh["condition_estimate"]


def resolved_history(request, history, replay):
    """Check the author's precision claims before accepting a numerical match."""
    from .reference_numeric import divergence_resolved

    dims = dict(zip(request["subsystem_labels"], request["subsystem_dims"]))
    refs = history["reference_diagnostics"]
    regions = [(None, math.prod(dims.values()))]
    for window in request["windows"]:
        regions.append((window["id"], math.prod(dims[k] for k in window["keep"])))

    def region(obj, name):
        return obj["global"] if name is None else obj["windows"][name]

    for name, dimension in regions:
        diag = region(refs, name)
        for key, state in history["unique_states"].items():
            old = region(state, name)["supplied_reference"]
            new = region(replay["unique_states"][key], name)["supplied_reference"]
            for field, estimate, factor in (
                ("D_bits", "D_roundoff_estimate_bits", 2),
                ("Dmax_unsmoothed_bits", "Dmax_roundoff_estimate_bits", 4),
            ):
                value = old[field]
                # Only an independently reproduced identity can justify zero.
                if value is None:
                    continue
                if new[field] == 0.0:
                    if value != 0.0:
                        return False
                    continue
                if not _estimate_matches(diag, estimate, factor):
                    return False
                if not divergence_resolved(
                    value, diag[estimate], dimension, diag["minimum_eigenvalue"]
                ):
                    return False
    return True


def comparable_reference_history(history, replay):
    """Return a comparison copy. No archived data or reported diagnostics are changed."""
    left = deepcopy(history)
    refs = left["reference_diagnostics"]
    right = replay["reference_diagnostics"]
    names = [("global", None), *(("windows", k) for k in right["windows"])]

    def region(obj, section, name):
        return obj[section] if name is None else obj[section][name]

    for section, name in names:
        old_diag = region(refs, section, name)
        new_diag = region(right, section, name)
        # Derive tolerances only from the local recomputation; never let
        # archived error estimates enlarge an acceptance interval.
        for key, frame in left["unique_states"].items():
            old = region(frame, section, name)
            new = region(replay["unique_states"][key], section, name)
            for field, estimate in (
                ("D_bits", "D_roundoff_estimate_bits"),
                ("Dmax_unsmoothed_bits", "Dmax_roundoff_estimate_bits"),
                ("transfer_defect_bits", "D_roundoff_estimate_bits"),
            ):
                dest = (
                    old
                    if field == "transfer_defect_bits"
                    else old["supplied_reference"]
                )
                source = (
                    new
                    if field == "transfer_defect_bits"
                    else new["supplied_reference"]
                )
                error = new_diag.get(estimate)
                if (
                    type(error) is float
                    and type(dest.get(field)) is float
                    and type(source.get(field)) is float
                    and source[field] != 0.0
                    and dest[field] != 0.0
                    and (dest[field] > 0) == (source[field] > 0)
                    and abs(dest[field] - source[field]) <= min(1e-5, 2 * error)
                ):
                    dest[field] = source[field]
        _reconcile_diagnostics(old_diag, new_diag)
    for key, state in left["unique_states"].items():
        if "state_diagnostics" in state:
            _reconcile_diagnostics(
                state["state_diagnostics"],
                replay["unique_states"][key]["state_diagnostics"],
            )
    return left


def precision_transitions(history, replay):
    """Identify per-observable precision crossings while retaining a mismatch verdict."""
    changes = []
    for frame in replay["frames"]:
        key = frame["state"]
        if key not in history["unique_states"]:
            continue
        old, new = history["unique_states"][key], replay["unique_states"][key]
        for region in [None, *new["windows"]]:

            def local(obj, region=region):
                return (
                    obj["global"] if region is None else obj["windows"].get(region, {})
                )

            a, b = local(old), local(new)
            if not a or not b:
                continue
            ad, bd = (
                local(history["reference_diagnostics"]),
                local(replay["reference_diagnostics"]),
            )
            crossed, reproduced = [], []
            for field, label, estimate in [
                ("D_bits", "D", "D_roundoff_estimate_bits"),
                ("Dmax_unsmoothed_bits", "Dmax", "Dmax_roundoff_estimate_bits"),
            ]:
                prev, now = (
                    a["supplied_reference"][field],
                    b["supplied_reference"][field],
                )
                bound = bd.get(estimate)
                if (prev is None) != (now is None) and all(
                    type(d.get(estimate)) is float for d in (ad, bd)
                ):
                    if (ad[estimate] <= ad["comparison_target_bits"]) != (
                        bound <= bd["comparison_target_bits"]
                    ):
                        crossed.append(label)
                elif (
                    type(prev) is float
                    and type(now) is float
                    and abs(prev - now) <= min(1e-5, max(1e-10, 2 * (bound or 0)))
                ):
                    reproduced.append(label)
            if crossed:
                changes.append(
                    {
                        "region": region or "global",
                        "coordinate": frame["coordinate"],
                        "crossed": crossed,
                        "reproduced": reproduced,
                    }
                )
    return changes
