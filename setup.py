"""Stamp the verified source commit into both distribution formats."""

import re
import shutil
import subprocess
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py
from setuptools.command.sdist import sdist

ROOT = Path(__file__).resolve().parent
IDENTITY = Path("rcc_refcert/_build_identity.py")


def stamp(path):
    from_file = (ROOT / "src" / IDENTITY).read_text(encoding="utf-8")
    match = re.search(r'^REVISION = "([0-9a-f]{40})"$', from_file, re.MULTILINE)
    if match:
        revision = match.group(1)
    elif (ROOT / ".git").exists():
        revision = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, text=True
        ).strip()
        if subprocess.call(["git", "diff", "--quiet", "HEAD", "--"], cwd=ROOT):
            raise ValueError("Commit tracked changes before building a distribution.")
    else:
        raise ValueError(
            "Build from a Git checkout, a git archive, or a stamped sdist."
        )
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a full source commit for this distribution.")
    # sdist may hard-link its release tree to the checkout.
    path.unlink(missing_ok=True)
    path.write_text(f'REVISION = "{revision}"\n', encoding="utf-8")


class BuildPackage(build_py):
    def run(self):
        super().run()
        if self.editable_mode:
            return  # Editable installs read the checkout directly.
        stamp(Path(self.build_lib) / IDENTITY)
        package = Path(self.build_lib) / "rcc_refcert"
        documents = package / "docs"
        documents.mkdir(exist_ok=True)
        for source in (ROOT / "docs").glob("*.md"):
            # Source-tree links into the package have a shorter path in a wheel.
            content = source.read_text(encoding="utf-8").replace(
                "](../src/rcc_refcert/", "](../"
            )
            (documents / source.name).write_text(content, encoding="utf-8")
        for source in (ROOT / "docs").glob("model-proof*.json"):
            shutil.copyfile(source, documents / source.name)
        figure = Path("assets/baihua-stabilizer-checks.png")
        (documents / figure.parent).mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "docs" / figure, documents / figure)
        for name in (
            "README.md",
            "CHANGELOG.md",
            "CITATION.cff",
            "CONTRIBUTING.md",
            "LICENSE",
            "NOTICE.md",
            "RCC_Quickstart.ipynb",
            "RCC_Bounds_Quickstart.ipynb",
            "RCC_Workflows_Quickstart.ipynb",
        ):
            content = (ROOT / name).read_text(encoding="utf-8")
            content = content.replace("](src/rcc_refcert/", "](").replace(
                "](results/reference_report.md)",
                "](reference_data/reference_report.md)",
            )
            (package / name).write_text(content, encoding="utf-8")
        licenses = package / "LICENSES"
        licenses.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "LICENSES/CC-BY-4.0.txt", licenses / "CC-BY-4.0.txt")
        examples = package / "examples"
        examples.mkdir(exist_ok=True)
        for name in (
            "custom_model_workflow.py",
            "cyclic_reset_workflow.py",
            "paired_reset_lower_bound.py",
            "check_diagonal_action.py",
            "numerical_cost_workflow.py",
            "half_erasure.json",
            "osaka_pc001.py",
            "isoentropic_spectral_skew.py",
            "tfd_thermal_reference.py",
        ):
            shutil.copyfile(ROOT / "examples" / name, examples / name)
        data = examples / "data"
        data.mkdir(exist_ok=True)
        counts = "pm_umbrella_prepcert_counts_pc001.csv"
        shutil.copyfile(ROOT / "examples" / "data" / counts, data / counts)


class BuildSource(sdist):
    def make_release_tree(self, base_dir, files):
        super().make_release_tree(base_dir, files)
        stamp(Path(base_dir) / "src" / IDENTITY)


setup(cmdclass={"build_py": BuildPackage, "sdist": BuildSource})
