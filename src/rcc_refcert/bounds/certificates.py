"""Bind finite-control H.3/H.4 numerical evidence to a declared bound task."""

from __future__ import annotations

import hashlib
import math
from dataclasses import fields, is_dataclass
from fractions import Fraction

import numpy as np

from ..bellman_choi import BellmanChoiCertificate, verify_bellman_choi
from ..limits import (
    DEFAULT_LIMITS,
    ComputationLimits,
    ResourceLimitError,
    check_certificate_budget,
)
from ..model import FiniteControlModel
from ..reference_potential import (
    ReferencePotentialCertificate,
    verify_reference_potential,
)
from ..status import CheckOutcome
from .contracts import MATRIX_HASH_FORMAT, Task, canonical_hash, text
from .scalar import BudgetError, InputError


def _array_snapshot(value: np.ndarray) -> dict:
    dtype = value.dtype.newbyteorder("<")
    if dtype.kind not in "biufc" or (dtype.itemsize > (16 if dtype.kind == "c" else 8)):
        raise InputError("matrix hashing requires a standard numeric NumPy dtype")
    digest = hashlib.sha256()
    # C-order chunks preserve logical entries without flattening the whole array.
    with np.nditer(
        value,
        flags=["external_loop", "buffered", "zerosize_ok"],
        op_flags=["readonly"],
        op_dtypes=[dtype],
        order="C",
        buffersize=8192,
    ) as chunks:
        for chunk in chunks:
            digest.update(chunk.tobytes(order="C"))
    return {
        "array_format": MATRIX_HASH_FORMAT,
        "shape": list(value.shape),
        "dtype": dtype.str,
        "sha256": digest.hexdigest(),
    }


def _check_binding_budget(model, certificate, limits: ComputationLimits) -> None:
    try:
        check_certificate_budget(model, certificate, limits)
    except ResourceLimitError as exc:
        raise BudgetError(str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise InputError(str(exc)) from exc


def _snapshot(value):
    """Hash exact binary inputs, with explicit shapes and dictionary keys."""
    if is_dataclass(value):
        return {f.name: _snapshot(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, np.ndarray):
        return _array_snapshot(value)
    if isinstance(value, (complex, np.complexfloating)):
        return {"real": float(value.real).hex(), "imag": float(value.imag).hex()}
    if isinstance(value, (float, np.floating)):
        return {"binary_float": float(value).hex()}
    if isinstance(value, dict):
        entries = [[_snapshot(k), _snapshot(v)] for k, v in value.items()]
        return sorted(entries, key=lambda item: canonical_hash(item[0]))
    if isinstance(value, (tuple, list)):
        return [_snapshot(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    return value


def with_reference_certificate(
    task_declaration: dict,
    model: FiniteControlModel,
    certificate: BellmanChoiCertificate | ReferencePotentialCertificate,
    *,
    source: str,
    tol: float = 1e-10,
    limits: ComputationLimits = DEFAULT_LIMITS,
) -> dict:
    """Return a new task using a freshly verified H.3/H.4 upper constant.

    The task ID must match the model name and its reference must be the
    nominal uniform state of the declared dimension. Hashes bind the actual
    model and certificate inputs. ``limits`` bounds the matrix preflight estimate
    before reference allocation, input hashing or numerical verification.
    The matrix check supplies numerical evidence for the upper constant.
    RCon, TC and RA take their evidence from the task declaration.
    Use before freezing any acquisition protocol, since the task changes.
    """
    task = Task.from_dict(task_declaration)
    text(source, "certificate source")
    if task.dimension > 1024:
        raise BudgetError(
            "certificate adapter reference dimension exceeds 1024 before dense allocation"
        )
    if not isinstance(model, FiniteControlModel):
        raise InputError("a finite-control model is required")
    if (
        model.name != task.declaration["model"]["id"]
        or model.output_dim != task.dimension
    ):
        raise InputError(
            "certificate model identity or output dimension differs from the task"
        )
    if isinstance(certificate, BellmanChoiCertificate):
        method, verifier = "H.3", verify_bellman_choi
    elif isinstance(certificate, ReferencePotentialCertificate):
        method, verifier = "H.4", verify_reference_potential
    else:
        raise InputError(
            "supply the H.3 or H.4 proof object so the verifier can recompute the upper constant"
        )
    _check_binding_budget(model, certificate, limits)
    if not np.array_equal(
        model.reference_state, np.eye(task.dimension) / task.dimension
    ):
        raise InputError(
            "the certificate reference must be the declared nominal uniform state. Construct the model reference with np.eye(d) / d and verify the binding again."
        )
    model_hash = canonical_hash(_snapshot(model))
    certificate_hash = canonical_hash(_snapshot(certificate))
    report = verifier(model, certificate, tol=tol, limits=limits)
    if report.outcome is not CheckOutcome.PASS or report.constant is None:
        evidence = [f"tol={tol:g}"]
        for check in report.checks:
            if check.outcome in (CheckOutcome.FAIL, CheckOutcome.INCONCLUSIVE):
                evidence.append(f"{check.name}: {check.message}")
        if report.constant_error_bound is not None:
            evidence.append(f"constant_error_bound={report.constant_error_bound:.8g}")
        if report.candidate_constant is not None:
            budget = tol * max(1.0, report.candidate_constant)
            evidence.append(f"constant correction threshold={budget:.8g}")
        raise InputError(
            f"{method} verification is {report.outcome.value}; no usable upper constant. "
            + " | ".join(evidence)
        )
    if not math.isfinite(report.constant) or report.constant < 0:
        raise InputError("certificate returned an invalid upper constant")
    # Converting via str(float) could round the propagated upper endpoint down.
    upper = max(Fraction(1), Fraction.from_float(float(report.constant)))
    result = task.declaration
    result["model"]["reference_domination"] = {
        "upper_constant": str(upper),
        "source": source,
        "source_kind": "numerical_upper_constant",
        "evidence": {
            "method": method,
            "outcome": "pass",
            "level": report.evidence.value,
            "model_id": model.name,
            "reference_id": result["model"]["reference_id"],
            "model_sha256": model_hash,
            "certificate_sha256": certificate_hash,
            "input_hash_format": MATRIX_HASH_FORMAT,
            "reported_constant_exact": str(Fraction.from_float(float(report.constant))),
            "tolerance_exact": str(Fraction.from_float(float(tol))),
        },
    }
    return Task.from_dict(result).declaration
