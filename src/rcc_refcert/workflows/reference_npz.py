"""Read a bounded snapshot of named numeric arrays into a portable analysis request."""

import hashlib
import io
import math
import re
import stat
import zipfile
from pathlib import Path

import numpy as np

from ..bundle_storage import _preflight_directory
from .core import InputError, WorkflowLimits, check_size, layout
from .reference_series import density_series_request, reference_series_request

MAX_BYTES = 64 * 1024 * 1024


def _array(archive, name, shape, kinds, limits):
    if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+", name):
        raise InputError("array name: expected a single NPZ key")
    try:
        info = archive.getinfo(name + ".npy")
    except KeyError as exc:
        raise InputError(f"missing NPZ array {name!r}") from exc
    with archive.open(info) as member:
        version = np.lib.format.read_magic(member)
        readers = {
            (1, 0): np.lib.format.read_array_header_1_0,
            (2, 0): np.lib.format.read_array_header_2_0,
        }
        if version not in readers:
            raise InputError(f"{name}: unsupported NPY header version {version}")
        actual, fortran, dtype = readers[version](member, max_header_size=8192)
        if (
            len(shape) != len(actual)
            or any(
                type(a) is not int or a <= 0 or (b is not None and a != b)
                for a, b in zip(actual, shape)
            )
            or dtype.kind not in kinds
            or dtype.itemsize > (16 if dtype.kind == "c" else 8)
        ):
            raise InputError(f"{name}: unsupported array shape or dtype")
        check_size(
            "NPZ array elements",
            math.prod(actual),
            limits.max_matrix_elements,
        )
        if shape[0] is None:
            check_size("frames", actual[0], limits.max_trajectory_states)
        size = dtype.itemsize * math.prod(actual)
        if info.file_size != member.tell() + size:
            raise InputError(f"{name}: NPY size disagrees with header")
        raw = member.read(size + 1)
        if len(raw) != size:
            raise InputError(f"{name}: incomplete NPY data")
    return np.frombuffer(raw, dtype=dtype).reshape(
        actual, order="F" if fortran else "C"
    )


def reference_series_from_npz(
    path,
    *,
    ket_array=None,
    density_array=None,
    coordinate_array,
    reference_array,
    dims,
    labels,
    expected_sha256=None,
    limits=None,
    **settings,
):
    """Import a ket or density series and its reference from one NPZ snapshot."""
    if (ket_array is None) == (density_array is None):
        raise InputError("select exactly one of ket_array and density_array")
    limits = WorkflowLimits.from_value(limits)
    _, _, d = layout(dims, labels, limits=limits)
    check_size("reference_matrix_elements", d * d, limits.max_matrix_elements)
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    check_size("NPZ archive bytes", len(raw), MAX_BYTES)
    sha = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and sha != expected_sha256:
        raise InputError("NPZ SHA-256 differs from expected_sha256")
    snapshot = io.BytesIO(raw)
    _preflight_directory(snapshot, size=len(raw))
    try:
        with zipfile.ZipFile(snapshot) as archive:
            seen = set()
            total = 0
            for info in archive.infolist():
                if (
                    info.filename in seen
                    or not re.fullmatch(r"[\w.-]+\.npy", info.filename)
                    or info.flag_bits & 1
                    or stat.S_ISLNK(info.external_attr >> 16)
                    or info.compress_type
                    not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                ):
                    raise InputError("unsupported NPZ member")
                seen.add(info.filename)
                total += info.file_size
            check_size("NPZ uncompressed bytes", total, MAX_BYTES)
            if density_array is None:
                states = _array(archive, ket_array, (None, d), "fciu", limits)
            else:
                states = _array(archive, density_array, (None, d, d), "fciu", limits)
            coordinates = _array(
                archive, coordinate_array, (len(states),), "fiu", limits
            )
            sigma = _array(archive, reference_array, (d, d), "fciu", limits)
    except (zipfile.BadZipFile, EOFError) as exc:
        raise InputError("invalid NPZ archive or array") from exc
    builder = (
        reference_series_request if density_array is None else density_series_request
    )
    request = builder(
        states,
        coordinates,
        dims=dims,
        labels=labels,
        reference_density=sigma,
        **settings,
    )
    request["npz_sha256"] = sha
    return request
