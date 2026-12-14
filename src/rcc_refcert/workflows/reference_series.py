"""Reference analysis for series of normalized kets, density matrices or exact diagonal weights."""

import base64
import binascii
import math
from collections import Counter

import numpy as np

from . import reference_diagonal as diagonal
from .core import (
    InputError,
    WorkflowLimits,
    check_size,
    digest,
    keys,
    layout,
    require_int,
    text,
)
from .reference_identity import ExactState, same_marginal
from .reference_numeric import (
    Reference,
    prepare_density,
    prepare_ket,
    reduce_ket,
    state_spectrum,
)
from .windows import reduced_matrix, window_configuration

REQUEST = "rcc-refcert.reference-analysis-request"
POLICY = "binary64_reference_v3"


def _number(x, field):
    if (
        type(x) not in (float, int)
        or (type(x) is int and abs(x) > 2**53)
        or not math.isfinite(x)
    ):
        raise InputError(f"{field}: expected a finite real number")
    return float(x)


def _pack(array, shape):
    a = np.asarray(array)
    if (
        a.shape != shape
        or a.dtype.kind not in "fcui"
        or a.dtype.itemsize > (16 if a.dtype.kind == "c" else 8)
    ):
        raise InputError("expected a numeric array matching the declared layout")
    if a.dtype.kind in "iu" and (np.any(a > 2**53) or np.any(a < -(2**53))):
        raise InputError("array integer exceeds exact binary64 range")
    if not np.all(np.isfinite(a)):
        raise InputError("nonfinite array element")
    return {
        "shape": list(shape),
        "dtype": "<c16",
        "data": base64.b64encode(np.asarray(a, dtype="<c16").tobytes()).decode("ascii"),
    }


def _unpack(obj, shape):
    keys(obj, {"shape", "dtype", "data"}, name="array")
    size = 16 * math.prod(shape)
    if (
        obj["dtype"] != "<c16"
        or not isinstance(obj["shape"], list)
        or any(type(n) is not int for n in obj["shape"])
        or tuple(obj["shape"]) != shape
        or not isinstance(obj["data"], str)
        or len(obj["data"]) != 4 * ((size + 2) // 3)
    ):
        raise InputError("array payload disagrees with declared shape or dtype")
    try:
        raw = base64.b64decode(obj["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InputError("invalid base64 array") from exc
    if len(raw) != size:
        raise InputError("array byte count differs from declared shape")
    a = np.frombuffer(raw, dtype="<c16").reshape(shape)
    if not np.all(np.isfinite(a)):
        raise InputError("nonfinite array element")
    return a


def reference_series_request(
    kets,
    coordinates,
    **settings,
):
    """Build a portable request for normalized kets in tensor order."""
    return _series_request(kets, coordinates, state_kind="ket", **settings)


def density_series_request(densities, coordinates, **settings):
    """Analyze mixed or pure density matrices against a supplied density."""
    return _series_request(densities, coordinates, state_kind="density", **settings)


def diagonal_series_request(weights, coordinates, *, reference_weights, **settings):
    """Analyze exact diagonal supports given integer weights in tensor order."""
    return _series_request(
        weights,
        coordinates,
        state_kind="diagonal_weights",
        reference_density=reference_weights,
        **settings,
    )


def _series_request(
    states,
    coordinates,
    *,
    state_kind,
    dims,
    labels,
    windows,
    partition,
    reference_density,
    g_bits,
    source,
    coordinate_name="time",
    reference_source,
    scale_source,
    limits=None,
):
    limits = WorkflowLimits.from_value(limits)
    _, _, d = layout(dims, labels, limits=limits)
    if not 0 < len(states) == len(coordinates) <= 256:
        raise InputError("supply one to 256 states with matching coordinates")
    check_size(
        "reference_elements",
        d if state_kind == "diagonal_weights" else d * d,
        limits.max_matrix_elements,
    )
    objects = {}
    elements = 0

    def add(a, shape):
        nonlocal elements
        obj = (
            diagonal.weights_object(a, d)
            if state_kind == "diagonal_weights"
            else _pack(a, shape)
        )
        key = digest(obj)
        if key not in objects:
            elements += d if state_kind == "diagonal_weights" else math.prod(shape)
            check_size("unique_array_elements", elements, limits.max_matrix_elements)
            objects[key] = obj
        return key

    ref = add(reference_density, (d, d))
    frames = []
    state_shape = (d, d) if state_kind == "density" else (d,)
    for v, t in zip(states, coordinates):
        if isinstance(t, np.generic):
            t = t.item()
        frames.append(
            {"state": add(v, state_shape), "coordinate": _number(t, "coordinate")}
        )
    return {
        "schema": REQUEST,
        "schema_version": 2 if state_kind == "ket" else 3,
        **({} if state_kind == "ket" else {"state_kind": state_kind}),
        "numeric_policy": "exact_diagonal_support_v1"
        if state_kind == "diagonal_weights"
        else POLICY,
        "basis_order": "tensor_msb_first",
        "subsystem_dims": list(dims),
        "subsystem_labels": list(labels),
        "objects": objects,
        "frames": frames,
        "global_reference": ref,
        "reference_source": text(reference_source, "reference_source"),
        "windows": windows,
        "partition": partition,
        "g_bits": _number(g_bits, "g_bits"),
        "scale_source": text(scale_source, "scale_source"),
        "source": text(source, "source"),
        "coordinate_name": text(coordinate_name, "coordinate_name"),
    }


def _matrix_defect(target, reference, region, state, ref, pure):
    """Evaluate Tr[(rho - sigma) log2(sigma)] without subtracting entropies."""
    q = reference.diagonal_weights
    if q is not None:
        q = diagonal.marginal(q, reference.dims, region)
        if min(q) == max(q):
            return 0.0
        p = target.diagonal_weights if target is not None else None
        if p is not None:
            return diagonal.transfer_defect(
                diagonal.marginal(p, target.dims, region), q
            )
    if not ref.usable:
        return None
    if pure:
        populations = np.abs(ref.vecs.conj().T @ state) ** 2
    else:
        populations = np.diag(ref.vecs.conj().T @ state @ ref.vecs).real
    logs = np.log2(ref.vals)
    value = math.fsum(float(x) for x in (populations - ref.vals) * logs)
    # A working-precision sign guard, not an exact support test.
    scale = max(1.0, float(np.max(np.abs(logs))))
    guard = ref.d_error + 64 * math.ulp(1.0) * len(logs) * scale
    return value if abs(value) > guard else None


def analyze_reference(request, *, limits=None):
    return _analyze_reference(request, limits=limits, revision=diagonal.REVISION)


def _analyze_reference(request, *, limits, revision, diagonal_keys=None):
    """Evaluate uniform-reference RCC and relative entropy to a supplied density."""
    archived = revision == 5
    limits = WorkflowLimits.from_value(limits)
    version = request.get("schema_version") if isinstance(request, dict) else None
    keys(
        request,
        {
            "schema",
            "schema_version",
            "numeric_policy",
            "basis_order",
            "subsystem_dims",
            "subsystem_labels",
            "objects",
            "frames",
            "global_reference",
            "reference_source",
            "windows",
            "partition",
            "g_bits",
            "scale_source",
            "source",
            "coordinate_name",
        },
        {"npz_sha256", "state_kind"} if version == 3 else {"npz_sha256"},
        name="reference request",
    )
    if "npz_sha256" in request and (
        not isinstance(request["npz_sha256"], str)
        or len(request["npz_sha256"]) != 64
        or any(c not in "0123456789abcdef" for c in request["npz_sha256"])
    ):
        raise InputError("npz_sha256: expected a lowercase SHA-256 digest")
    kind = request.get("state_kind") if version == 3 else "ket"
    exact_support = kind == "diagonal_weights"
    policy = "exact_diagonal_support_v1" if exact_support else POLICY
    if (
        request["schema"] != REQUEST
        or require_int(request["schema_version"], "schema_version", 1) not in (1, 2, 3)
        or (version == 3 and kind not in ("density", "diagonal_weights"))
        or request["numeric_policy"] != policy
        or request["basis_order"] != "tensor_msb_first"
    ):
        raise InputError(
            "unsupported reference request version, basis or calculation policy"
        )
    for k in ("source", "reference_source", "scale_source", "coordinate_name"):
        text(request[k], k)
    g = _number(request["g_bits"], "g_bits")
    if g <= 0:
        raise InputError("g_bits must be positive")
    dims, labels, d = layout(
        request["subsystem_dims"], request["subsystem_labels"], limits=limits
    )
    check_size(
        "reference_elements", d if exact_support else d * d, limits.max_matrix_elements
    )
    windows, partition = window_configuration(
        request["windows"], request["partition"], labels
    )
    check_size("windows", len(windows), limits.max_windows)
    frames = request["frames"]
    if not isinstance(frames, list) or not frames:
        raise InputError("frames: supply a nonempty series")
    check_size("frames", len(frames), limits.max_trajectory_states)
    objects = request["objects"]
    if not isinstance(objects, dict):
        raise InputError("objects: expected a content-addressed dictionary")
    ref_key = text(request["global_reference"], "global_reference")
    used = {ref_key}
    for frame in frames:
        keys(frame, {"state", "coordinate"}, name="frame")
        used.add(text(frame["state"], "state reference"))
        _number(frame["coordinate"], "coordinate")
    if used != set(objects):
        raise InputError("missing or unused reference/state object")
    state_shape = (d, d) if kind == "density" else (d,)
    ref_size = d if exact_support else d * d
    check_size(
        "unique_array_elements",
        ref_size + (len(used) - 1) * math.prod(state_shape),
        limits.max_matrix_elements,
    )
    if any(k != digest(obj) for k, obj in objects.items()):
        raise InputError("array content digest mismatch")
    all_axes = tuple(range(len(dims)))

    def axes(keep):
        return tuple(i for i, k in enumerate(labels) if k in keep)

    kept = {w["id"]: axes(w["keep"]) for w in windows}
    regions = {all_axes, *kept.values()}
    if partition is not None:
        regions.update(axes(p) for p in partition.values())

    def dimension(region):
        return math.prod(dims[i] for i in region)

    check_size(
        "cached_reference_elements",
        sum(dimension(r) if exact_support else dimension(r) ** 2 for r in regions),
        limits.max_matrix_elements,
    )
    if exact_support:
        sigma = diagonal.unpack_weights(objects[ref_key], d)
        references = {r: diagonal.marginal(sigma, dims, r) for r in regions}
        charges = {
            r: (
                diagonal.compare_weights(ref, [1] * len(ref), revision=revision)[
                    "D_bits"
                ]
                if revision >= 7
                else math.log2(dimension(r)) - diagonal.entropy(ref)
            )
            for r, ref in references.items()
        }
        support_info = {
            "support_inference": "exact integer weights in the declared basis"
        }
        ref_diagnostics = {r: support_info for r in regions}
    else:
        raw_sigma = _unpack(objects[ref_key], (d, d))
        sigma = Reference(raw_sigma)
        exact_reference = ExactState(raw_sigma, dims, sigma)
        common_valid = (
            kind == "density"
            and ref_key in {f["state"] for f in frames}
            and exact_reference.valid
        )
        references = {
            r: (
                sigma
                if r == all_axes
                else Reference(reduced_matrix(sigma.sigma, dims, r))
            )
            for r in regions
        }
        ref_diagnostics = {r: ref.diagnostics for r, ref in references.items()}
        charges = {}
        if version >= 2:
            for region, ref in references.items():
                charges[region], estimate = ref.charge()
                ref.diagnostics["charge_roundoff_estimate_bits"] = estimate
    computed = {}
    partial = False
    for frame in frames:
        key = frame["state"]
        if key in computed:
            continue
        if exact_support:
            state = diagonal.unpack_weights(objects[key], d)
            diagnostics = support_info
        else:
            raw_state = _unpack(objects[key], state_shape)
            if kind == "density":
                state, _, diagnostics = prepare_density(raw_state)
            else:
                state, diagnostics = prepare_ket(raw_state)
            exact_target = ExactState(raw_state, dims) if key != ref_key else None
        weights = None
        if exact_support and revision >= 7:
            weights = state
        elif kind == "density" and revision >= 10:
            obj = exact_target if exact_target is not None else exact_reference
            weights = obj.diagonal_weights
        if weights is not None and diagonal_keys is not None:
            diagonal_keys.add(key)
        by_region = {}
        for region, ref in references.items():
            if exact_support:
                target = diagonal.marginal(state, dims, region)
                entropy, top = diagonal.entropy(target), max(target) / sum(target)
                relative = diagonal.compare_weights(
                    target, ref, archived=archived, revision=revision
                )
                if revision >= 9 and relative["status"] == "partial_numeric":
                    relative.update(
                        D_status="numerical_unresolved", Dmax_status="finite_numeric"
                    )
            else:
                pure = kind == "ket" and region == all_axes
                if region == all_axes:
                    rho = state
                elif kind == "ket":
                    rho = reduce_ket(state, dims, list(region))
                else:
                    rho = reduced_matrix(state, dims, region)
                entropy, top = (0.0, 1.0) if pure else state_spectrum(rho)[:2]
                identical = common_valid and key == ref_key
                if exact_target is not None:
                    identical = same_marginal(
                        exact_target, exact_reference, region, rho, ref, ket=pure
                    )
                relative = ref.evaluate(
                    rho,
                    pure=pure,
                    identical=identical,
                    archived=archived,
                )
            partial |= relative["status"] in ("numerical_unresolved", "partial_numeric")
            if weights is not None:
                populations = (
                    target
                    if exact_support
                    else diagonal.marginal(weights, dims, region)
                )
                uniform = diagonal.compare_weights(
                    populations, [1] * len(populations), revision=revision
                )
                du = uniform["D_bits"]
                uniform_dmax = uniform["Dmax_unsmoothed_bits"]
            else:
                du = math.log2(dimension(region)) - entropy
                uniform_dmax = math.log2(dimension(region) * top)
            partial |= du is None
            if du is not None and not math.isfinite(du / g):
                raise InputError("g_bits gives a result outside binary64 range")
            by_region[region] = {
                "entropy_bits": entropy,
                "uniform_D_bits": du,
                "uniform_Dmax_unsmoothed_bits": uniform_dmax,
                "uniform_state_rcc": None if du is None else du / g,
                "supplied_reference": relative,
            }
            if exact_support:
                by_region[region]["analytic_allocation"] = diagonal.analytic_allocation(
                    target, ref, relative["status"] == "finite_numeric"
                )
            if version >= 2:
                charge = charges[region]
                supplied = relative["D_bits"]
                by_region[region]["reference_charge_bits"] = charge
                if exact_support and revision >= 7:
                    calculate = (
                        diagonal.transfer_defect
                        if revision >= 8
                        else diagonal.legacy_transfer_defect
                    )
                    defect = calculate(target, ref)
                elif not exact_support and identical:
                    defect = 0.0
                elif charge is not None and supplied is not None:
                    if not exact_support and revision >= 9:
                        defect = _matrix_defect(
                            exact_target, exact_reference, region, rho, ref, pure
                        )
                        partial |= defect is None
                    else:
                        defect = du - supplied - charge
                else:
                    defect = None
                if version == 3:
                    if relative["status"] == "positive_infinity":
                        status = "negative_infinity"
                    elif defect is None:
                        status = "numerical_unresolved"
                        partial = True
                    else:
                        status = "finite_numeric"
                    by_region[region]["transfer_defect_status"] = status
                by_region[region]["transfer_defect_bits"] = defect
        mi = None
        if partition is not None:
            if weights is not None and revision >= 9:
                mi = diagonal.partition_information(
                    weights,
                    dims,
                    axes(partition["left"]),
                    axes(partition["right"]),
                    revision=revision,
                )
                partial |= mi is None
            else:
                mi = sum(by_region[axes(p)]["entropy_bits"] for p in partition.values())
                if kind != "ket":
                    mi -= by_region[all_axes]["entropy_bits"]
        computed[key] = {
            "global": by_region[all_axes],
            "windows": {k: by_region[r] for k, r in kept.items()},
            "mutual_information_bits": mi,
            ("ket_diagnostics" if kind == "ket" else "state_diagnostics"): diagnostics,
        }
    request_hash = digest(request)
    return {
        "schema": "rcc-refcert.reference-analysis-result",
        "schema_version": request["schema_version"],
        "kind": "reference_analysis",
        "run_id": request_hash,
        "request_sha256": request_hash,
        "analysis_state": "partial" if partial else "completed",
        "numeric_policy": policy,
        "unit": "st_R",
        "g_bits": g,
        "scale_source": request["scale_source"],
        "reference_source": request["reference_source"],
        "source": request["source"],
        "coordinate_name": request["coordinate_name"],
        "windows": windows,
        "partition": partition,
        "frames": frames,
        "unique_states": computed,
        "reference_diagnostics": {
            "global": ref_diagnostics[all_axes],
            "windows": {k: ref_diagnostics[r] for k, r in kept.items()},
        },
        "process_cost": None,
        "scope": (
            "State-side RCC on the uniform scale and information in bits against the supplied reference."
        ),
    }


def render_reference(result, *, details=False):
    def bits(value):
        if value is None:
            return "unresolved"
        number = f"{value:.6g}"
        return f"{number} {'bit' if number in ('1', '-1') else 'bits'}"

    def regions(state):
        yield "Global", state["global"]
        for name, window in state["windows"].items():
            yield f"Window {name}", window

    frames = result["frames"]
    first = result["unique_states"][frames[0]["state"]]
    lines = [
        "State-side RCC and a change of reference",
        (
            f"C is the entropy deficit relative to the uniform state, divided by "
            f"g_R = {bits(result['g_bits'])}/st_R. D is the relative entropy "
            "to the supplied reference, in bits."
        ),
        f"Supplied reference: {result['reference_source']}",
    ]
    if result["windows"]:
        lines.append("Each window uses the reduced state of the same global reference.")
    if "reference_charge_bits" in first["global"]:
        lines.append(
            "The supplied reference carries Q = log2(d) - S(σ) bits. For the "
            "target ρ, D(ρ || I/d) - D(ρ || σ) = Q + δ, where δ is the "
            "target-dependent correction."
        )
        for label, region in regions(first):
            lines.append(f"  {label}: Q = {bits(region['reference_charge_bits'])}")
    coordinates = [frame["coordinate"] for frame in frames]
    counts = Counter(coordinates)
    for precision in range(6, 18):
        labels = {value: format(value, f".{precision}g") for value in counts}
        if len(set(labels.values())) == len(counts):
            break
    else:
        labels = {value: str(value) for value in counts}
    for i, frame in enumerate(frames):
        state = result["unique_states"][frame["state"]]
        value = frame["coordinate"]
        heading = f"{result['coordinate_name']}={labels[value]}"
        lines.append(f"{heading} (frame {i})" if counts[value] > 1 else heading)
        for label, region in regions(state):
            supplied = region["supplied_reference"]
            infinite = supplied["status"] == "positive_infinity"
            relative = (
                "+infinity (exact support)" if infinite else bits(supplied["D_bits"])
            )
            rcc = region["uniform_state_rcc"]
            values = [
                "C = unresolved" if rcc is None else f"C = {rcc:.6g} st_R",
                f"D = {relative}",
            ]
            if "transfer_defect_bits" in region:
                delta = (
                    "−infinity" if infinite else bits(region["transfer_defect_bits"])
                )
                values.append(f"δ = {delta}")
            if details or supplied["status"] == "partial_numeric":
                maximum = (
                    "+infinity" if infinite else bits(supplied["Dmax_unsmoothed_bits"])
                )
                values.append(f"unsmoothed Dmax = {maximum}")
            lines.append(f"  {label}: " + ", ".join(values))
        if state["mutual_information_bits"] is not None:
            partition = result["partition"]
            left = ", ".join(partition["left"]) or "empty"
            right = ", ".join(partition["right"]) or "empty"
            lines.append(
                f"  Mutual information ({left} | {right}): {bits(state['mutual_information_bits'])}"
            )
    if result["numeric_policy"] == "exact_diagonal_support_v1":
        lines.append(
            "Integer weights determine whether the target lies in the reference support. "
            "For nested uniform supports of power-of-two rank, the JSON result gives "
            "the exact allocation in bits."
        )
    if result["analysis_state"] == "partial":
        lines.append(
            "An unresolved comparison exceeds the precision available for that quantity. "
            "See the local support and conditioning diagnostics in the JSON result."
        )
    lines.append(
        "To express D in st_R, specify the control bandwidth for the supplied reference."
    )
    if details:
        lines.extend(
            [
                f"Uniform-reference scale: {result['scale_source']}",
                f"Request SHA-256: {result['request_sha256']}",
            ]
        )
    return "\n".join(lines) + "\n"
