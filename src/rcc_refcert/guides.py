"""Locate the researcher guide and model worksheets in either distribution."""

from pathlib import Path


def guide_directory() -> Path:
    package = Path(__file__).resolve().parent
    installed = package / "docs"
    return installed if installed.is_dir() else package.parents[1] / "docs"
