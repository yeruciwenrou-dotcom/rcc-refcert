"""Exercise installed bounds outside the source checkout, using only runtime dependencies."""

import json
import re
import subprocess
import sys
import tempfile
from importlib.metadata import distribution, version
from importlib.resources import files
from pathlib import Path
from urllib.parse import unquote, urlsplit

import rcc_refcert
from rcc_refcert.bounds import (
    bound_from_counts,
    bound_from_spectrum,
    load_template,
    replay_record,
)


def main():
    assert rcc_refcert.__version__ == version("rcc-refcert")
    assert (
        files("rcc_refcert.bounds")
        .joinpath("data", "bound_record.schema.json")
        .is_file()
    )
    root = Path(rcc_refcert.__file__).parent
    from rcc_refcert.guides import guide_directory

    guide = guide_directory()
    help_text = subprocess.check_output(
        [sys.executable, "-m", "rcc_refcert", "--help"], text=True
    )
    for name in ("AGENT_GUIDE.md", "MODEL_PROOF_OBLIGATION.md"):
        assert (guide / name).is_file() and str(guide / name) in help_text
    assert (
        "guide_directory" in rcc_refcert.__doc__
        and "replay_record" in rcc_refcert.__doc__
    )

    # The index renders this text independently of the installed guides.
    description = distribution("rcc-refcert").metadata.get_payload()
    assert (
        description.strip() == (guide / "PYPI.md").read_text(encoding="utf-8").strip()
    )
    for target in re.findall(r"\]\(([^)\s]+)\)", description):
        assert urlsplit(target).scheme == "https", target
    assert (guide / "EXPERIMENTAL_METHODS.md").is_file()

    for document in (*root.glob("*.md"), *root.glob("*.ipynb"), *guide.glob("*.md")):
        prose = document.read_text(encoding="utf-8")
        if document.suffix == ".ipynb":
            prose = "\n".join(
                "".join(cell["source"])
                for cell in json.loads(prose)["cells"]
                if cell["cell_type"] == "markdown"
            )
        for target in re.findall(r"\]\(([^)\s]+)\)", prose):
            url = urlsplit(target)
            if url.path and not url.scheme and not url.netloc:
                assert (document.parent / unquote(url.path)).is_file(), (
                    document.name,
                    target,
                )
    with tempfile.TemporaryDirectory() as temporary:
        for name in (
            "cyclic_reset_workflow",
            "paired_reset_lower_bound",
            "osaka_pc001",
            "isoentropic_spectral_skew",
            "tfd_thermal_reference",
        ):
            args = [sys.executable, str(root / "examples" / (name + ".py"))]
            if name == "osaka_pc001":
                args.extend(["--bundle", "osaka.rccbundle"])
            output = subprocess.check_output(args, cwd=temporary, text=True)
            if name == "osaka_pc001":
                replay = rcc_refcert.verify_analysis_bundle(
                    Path(temporary) / "osaka.rccbundle"
                )
                result = replay["fresh_result"]
                assert result["point_difference"] == "205/512"
                assert result["conclusion"] == "descriptive_only"
                assert result["confidence_interval"] is None
                assert (
                    "Preparation budget" not in output
                    and "declared independent" not in output
                )
            elif name == "isoentropic_spectral_skew":
                assert "Flat spectrum" in output and "Skewed spectrum" in output
                assert output.count("entropy 2 bits") == 2
            elif name == "tfd_thermal_reference":
                assert "0.163408 st_R" in output and "Window a" in output
                assert "1.47393119 bits" in output
        vigo = subprocess.run(
            [
                sys.executable,
                "-m",
                "rcc_refcert",
                "study",
                "import-counts",
                "--example",
                "ibm-vigo",
            ],
            check=True,
            capture_output=True,
            text=True,
            cwd=temporary,
        )
        readout = json.loads(vigo.stdout)
        assert readout["samples"] == 1024 and readout["counts"]["00101"] == 909
        data = files("rcc_refcert.workflows").joinpath("data")
        source = json.loads(data.joinpath("ibm_vigo_source.json").read_bytes())
        assert source["dataset_doi"] == "10.5281/zenodo.5197499"
        package = distribution("rcc-refcert")
        assert package.metadata["License-Expression"] == "MIT AND CC-BY-4.0"
        assert package.read_text("licenses/LICENSE") == (root / "LICENSE").read_text(
            encoding="utf-8"
        )
        assert "Jianqun Cheng" in package.metadata["Author"]
        assert source["dataset_doi"] in package.read_text("licenses/NOTICE.md")
        assert "Creative Commons Attribution 4.0" in package.read_text(
            "licenses/LICENSES/CC-BY-4.0.txt"
        )
        for name, compute in (
            ("spectrum", bound_from_spectrum),
            ("counts", bound_from_counts),
        ):
            result = compute(load_template(name))
            assert replay_record(result)["matches"]
            path = Path(temporary) / "request.json"
            path.write_text(json.dumps(load_template(name)), encoding="utf-8")
            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "rcc_refcert",
                    "bound",
                    name,
                    str(path),
                    "--format",
                    "json",
                ],
                check=True,
                capture_output=True,
                text=True,
                cwd=temporary,
            )
            assert json.loads(process.stdout) == result
    print(
        f"Installed {version('rcc-refcert')}: bounds, replay and the attributed Vigo readout passed."
    )


if __name__ == "__main__":
    main()
