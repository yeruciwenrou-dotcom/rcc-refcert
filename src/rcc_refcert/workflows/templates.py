"""Installed request templates, returned as independent editable objects."""

import json
from importlib.resources import files

from .core import InputError

_FILE_TEMPLATES = (
    "cyclic-reset",
    "algorithmic-cooling",
    "window-state",
    "reference-series",
)
_PVM_TEMPLATES = ("pvm-counts", "bell-ghz-counts", "product-counts", "retained-counts")


def load_workflow_template(name):
    """Return a fresh runnable cost, window or measurement request."""
    if name in _PVM_TEMPLATES:
        from .pvm_templates import pvm_template

        return pvm_template(name)
    if name not in _FILE_TEMPLATES:
        choices = _FILE_TEMPLATES + _PVM_TEMPLATES
        raise InputError(
            f"template: choose {', '.join(choices[:-1])}, or {choices[-1]}"
        )
    return json.loads(
        files("rcc_refcert.workflows")
        .joinpath("data", name + ".json")
        .read_text(encoding="utf-8")
    )
