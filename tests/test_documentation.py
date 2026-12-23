import json
import os
import re
import subprocess
import sys
from functools import cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

import quickstart
import rcc_refcert
from tools.render_pypi import render

ROOT = Path(__file__).resolve().parents[1]


def _python_blocks(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)\n```", text, flags=re.DOTALL)
    assert blocks, f"no Python example found in {path.name}"
    return "\n\n".join(blocks)


def test_reader_facing_python_examples_execute(tmp_path: Path) -> None:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src")
    for relative in (
        "README.md",
        "docs/MODEL_GUIDE.md",
        "docs/TERMINAL_BOUNDS.md",
    ):
        path = ROOT / relative
        completed = subprocess.run(
            [sys.executable, "-c", _python_blocks(path)],
            cwd=tmp_path,
            env=environment,
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr


def test_guided_quickstart_executes_from_repository_root() -> None:
    notebook = json.loads((ROOT / "RCC_Quickstart.ipynb").read_text(encoding="utf-8"))
    source = "\n\n".join(
        "".join(cell["source"])
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    )
    completed = subprocess.run(
        [sys.executable, "-c", source],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "Reference expectations: MATCH" in completed.stdout
    assert "Reference data: MATCH" in completed.stdout
    assert "Reference report: MATCH" in completed.stdout


def test_one_command_quickstart_runs_complete_gate(
    monkeypatch, tmp_path, capsys
) -> None:
    calls = []

    def record(command, **kwargs):
        calls.append((command, kwargs))
        stdout = (
            '{"artifact_role": "fresh-run-evidence", '
            '"schema": "rcc-refcert.reference-suite"}\n'
            if kwargs.get("capture_output")
            else None
        )
        return subprocess.CompletedProcess(command, 0, stdout=stdout)

    monkeypatch.setattr(quickstart, "ensure_environment", lambda: Path(sys.executable))
    monkeypatch.setattr(quickstart, "ensure_installation", lambda python: None)
    monkeypatch.setattr(quickstart, "GENERATED_RESULTS", tmp_path)
    monkeypatch.setattr(quickstart.subprocess, "run", record)

    assert quickstart.main([]) == 0
    assert calls[0][0][-2:] == ["-m", "pytest"]
    assert calls[1][0][-3:-1] == ["reproduce", "--check"]
    assert calls[1][0][-1] == str(ROOT / "results" / "reference_report.md")
    assert calls[2][0][-3:] == ["--format", "json", "--details"]
    assert all(kwargs["check"] is True for _, kwargs in calls)
    assert json.loads((tmp_path / "reference_suite.json").read_text()) == {
        "artifact_role": "fresh-run-evidence",
        "schema": "rcc-refcert.reference-suite",
    }
    output = capsys.readouterr().out
    assert "matched its reference results" in output
    assert "generated_results/reference_report.md" in output


def test_quickstart_reproduce_only_skips_tests(monkeypatch, tmp_path) -> None:
    calls = []

    def record(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                '{"artifact_role": "fresh-run-evidence", '
                '"schema": "rcc-refcert.reference-suite"}\n'
            ),
        )

    monkeypatch.setattr(quickstart, "ensure_environment", lambda: Path(sys.executable))
    monkeypatch.setattr(quickstart, "ensure_installation", lambda python: None)
    monkeypatch.setattr(quickstart, "GENERATED_RESULTS", tmp_path)
    monkeypatch.setattr(quickstart.subprocess, "run", record)

    assert quickstart.main(["--reproduce-only"]) == 0
    assert not any("pytest" in command for command in calls)
    assert any(command[-3:-1] == ["reproduce", "--check"] for command in calls)


def test_quickstart_installs_locked_dependencies_once(monkeypatch, tmp_path) -> None:
    calls = []

    def record(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    stamp = tmp_path / "environment-stamp"
    monkeypatch.setattr(quickstart, "STAMP_FILE", stamp)
    monkeypatch.setattr(quickstart.subprocess, "run", record)

    quickstart.ensure_installation(Path(sys.executable))
    quickstart.ensure_installation(Path(sys.executable))

    assert len(calls) == 1
    assert calls[0][0][-4:] == ["-e", ".[dev]", "-c", "requirements-quickstart.txt"]
    assert calls[0][1]["check"] is True
    assert stamp.read_text(encoding="utf-8").strip() == (
        quickstart._dependency_fingerprint()
    )


def test_quickstart_rejects_old_python_before_environment_creation(
    monkeypatch,
) -> None:
    monkeypatch.setattr(quickstart.sys, "version_info", (3, 9, 18))
    monkeypatch.setattr(quickstart.sys, "platform", "darwin")
    monkeypatch.setattr(
        quickstart,
        "ensure_environment",
        lambda: pytest.fail("the environment must not be created"),
    )

    with pytest.raises(SystemExit) as error:
        quickstart.main([])

    message = str(error.value)
    assert "requires Python 3.10 or newer" in message
    assert "current interpreter is Python 3.9.18" in message
    assert "python3 --version" in message
    assert "python3 quickstart.py" in message


def test_readme_documents_mac_and_notebook_entry_points() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    notebook = json.loads((ROOT / "RCC_Quickstart.ipynb").read_text(encoding="utf-8"))

    assert "python3 --version" in readme
    assert "python3 quickstart.py" in readme
    assert ".[notebook]" in readme
    assert "Python (rcc-refcert)" in readme
    assert notebook["metadata"]["kernelspec"] == {
        "display_name": "Python (rcc-refcert)",
        "language": "python",
        "name": "rcc-refcert",
    }


def test_notebook_cells_have_valid_unique_ids() -> None:
    notebook = json.loads((ROOT / "RCC_Quickstart.ipynb").read_text(encoding="utf-8"))
    cell_ids = [cell.get("id") for cell in notebook["cells"]]

    assert notebook["nbformat"] == 4
    assert notebook["nbformat_minor"] >= 5
    assert all(
        isinstance(cell_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", cell_id)
        for cell_id in cell_ids
    )
    assert len(cell_ids) == len(set(cell_ids))


@cache
def _git_document(ref, relative):
    # Source archives and shallow CI clones only carry the current file tree.
    if not (ROOT / ".git").exists():
        return None
    command = ["git", "-C", str(ROOT)]
    if subprocess.run(
        [*command, "cat-file", "-e", f"{ref}^{{commit}}"],
        capture_output=True,
        check=False,
    ).returncode:
        return None
    kind = subprocess.run(
        [*command, "cat-file", "-t", f"{ref}:{relative}"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert kind.returncode == 0, f"{ref}:{relative}"
    if kind.stdout.strip() == "tree" or not relative.lower().endswith(".md"):
        return ""
    return subprocess.check_output([*command, "show", f"{ref}:{relative}"]).decode()


def _anchors(markdown):
    anchors = set(re.findall(r'(?:id|name)="([^"]+)"', markdown))
    headings = {}
    for title in re.findall(
        r"^#{1,6} (.+)$",
        re.sub(r"^```.*?^```[^\n]*", "", markdown, flags=re.MULTILINE | re.DOTALL),
        flags=re.MULTILINE,
    ):
        base = re.sub(r"[^\w -]", "", title.strip().lower()).replace(" ", "-")
        n = headings.get(base, 0)
        anchors.add(f"{base}-{n}" if n else base)
        headings[base] = n + 1
    return anchors


def test_local_document_links_resolve() -> None:
    repo = "/yeruciwenrou-dotcom/rcc-refcert/"
    paths = [
        ROOT / n
        for n in ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", ".zenodo.json")
    ]
    for path in [*paths, *(ROOT / "docs").glob("*.md")]:
        source = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            fields = json.loads(source)
            source = fields["description"] + "\n" + fields.get("notes", "")
        links = re.findall(r"\[([^]\n]*)\]\(([^)\s]+)\)", source)
        links += [("", url) for url in re.findall(r'href="([^"]+)"', source)]
        for label, target in links:
            url = urlsplit(target)
            ref = None
            if url.netloc == "raw.githubusercontent.com" and url.path.startswith(repo):
                ref, relative = unquote(url.path.removeprefix(repo)).split("/", 1)
                dest = ROOT / relative
                # The generated PyPI page targets the tag being prepared.
                # Before tagging, check its figures against the source tree.
                if (
                    path == ROOT / "docs/PYPI.md"
                    and ref == "v" + rcc_refcert.__version__
                ):
                    assert dest.is_file(), (path, target)
                elif ref == "v" + rcc_refcert.__version__:
                    assert _git_document(ref, relative) is not None, (
                        f"Embedded asset depends on a release tag that is unavailable: {target}"
                    )
            elif url.netloc:
                if url.netloc != "github.com" or not url.path.startswith(repo):
                    continue
                parts = unquote(url.path.removeprefix(repo)).split("/", 2)
                if parts[0] == "commit":
                    displayed = re.search(
                        r"(?<![0-9a-f])[0-9a-f]{7,40}(?![0-9a-f])", label
                    )
                    if displayed:
                        assert parts[1].startswith(displayed[0]), (path, target, label)
                if parts[0] not in ("blob", "tree") or len(parts) < 3:
                    continue
                _, ref, relative = parts
                dest = ROOT / relative
            else:
                if url.scheme:
                    continue
                dest = (path.parent / unquote(url.path)).resolve() if url.path else path
            historical = _git_document(ref, relative) if ref else None
            if historical is None:
                assert dest.exists(), (path, target)
            if url.fragment and dest.suffix.lower() == ".md":
                document = (
                    historical
                    if historical is not None
                    else dest.read_text(encoding="utf-8")
                )
                assert unquote(url.fragment) in _anchors(document), (path, target)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    # Candidate instructions use the current wheel; historical evidence keeps its release links.
    pin = "v0.4.0" if "rc" in rcc_refcert.__version__ else "v" + rcc_refcert.__version__
    if "rc" in rcc_refcert.__version__:
        assert (
            f"rcc_refcert-{rcc_refcert.__version__}-py3-none-any.whl[plots]" in readme
        )
    assert f"/archive/refs/tags/{pin}.zip" in readme
    assert f"/releases/tag/{pin}" in readme
    assert 'id="040"' in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    if _git_document(pin, "examples/half_erasure.json") is None:
        assert (ROOT / "examples/half_erasure.json").is_file()


def test_release_metadata_and_install_examples_match_the_package():
    version = rcc_refcert.__version__
    zenodo = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))
    assert zenodo["version"] == version
    assert (
        f"version: {version}"
        in (ROOT / "CITATION.cff").read_text(encoding="utf-8").splitlines()
    )
    pages = [ROOT / "README.md", *ROOT.glob("*.ipynb"), *ROOT.glob("docs/*.md")]
    for path in pages:
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "pip install" in line:
                for pin in re.findall(
                    r"rcc[-_]refcert(?:\[[a-z,]+\])?(?:==|-)(\d+\.\d+\.\d+(?:rc\d+)?)",
                    line,
                ):
                    assert pin == version, (path, line)
        for candidate in re.findall(r"\b\d+\.\d+\.\d+rc\d+\b", text):
            assert candidate == version, (path, candidate)
    if "rc" in version:
        assert f"rcc_refcert-{version}-py3-none-any.whl" in zenodo["description"]


def test_package_description_follows_readme():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    package = (ROOT / "docs" / "PYPI.md").read_text(encoding="utf-8")
    assert package == render(readme, rcc_refcert.__version__), (
        "Regenerate the package description with python tools/render_pypi.py"
    )
    assert '<a id="' not in package
    assert not re.search(r"\$[^$\n]+\$", package)
    assert all(
        urlsplit(target).scheme == "https"
        for target in re.findall(r"\]\(([^)\s]+)\)", package)
    )


def test_package_description_pins_release_links_and_preserves_code():
    readme = "[Run](#run) [Guide](docs/guide.md#part)\n```sh\necho '$HOME $PWD'\n```\n"
    page = render(readme, "1.2.3")
    assert "/blob/v1.2.3/README.md#run)" in page
    assert "/blob/v1.2.3/docs/guide.md#part)" in page
    assert page.endswith("```sh\necho '$HOME $PWD'\n```\n")


def test_baihua_figure_uses_the_release_asset():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    image = "docs/assets/baihua-stabilizer-checks.png"
    assert (ROOT / image).is_file()
    assert readme.count(f"]({image})") == 1
    assert image not in render(readme, "0.5.0")
    raw = "https://raw.githubusercontent.com/yeruciwenrou-dotcom/rcc-refcert"
    for version, ref in (("0.5.1rc1", "HEAD"), ("0.5.1", "v0.5.1")):
        assert f"]({raw}/{ref}/{image})" in render(readme, version)


def test_refcert_credits_and_paper_citation() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    notice = (ROOT / "LICENSE").read_text(encoding="utf-8")
    software, article = (
        (ROOT / "CITATION.cff").read_text(encoding="utf-8").split("\nreferences:\n", 1)
    )
    article = article.split("  - type: data", 1)[0]
    zenodo = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))

    def names(block):
        return re.findall(r"family-names: (\w+)\n +given-names: (\w+)", block)

    authors = names(software)
    assert [f"{family}, {given}" for family, given in authors] == [
        entry["name"] for entry in zenodo["creators"]
    ]
    paper_authors = names(article)
    assert paper_authors == [("Liu", "HongZheng"), ("Tian", "YiNuo"), ("Wu", "Zhiyue")]
    assert authors == [*paper_authors, ("Cheng", "Jianqun")]

    def credit(pairs):
        *first, last = [f"{given} {family}" for family, given in pairs]
        return f"{', '.join(first)}, and {last}"

    assert credit(authors) in notice
    assert f"{credit(authors)}. *RCC RefCert" in readme
    assert f"{credit(paper_authors)}. *Structure-Fair" in readme
    assert "preferred-citation:" not in software


def test_published_examples_cite_the_original_datasets() -> None:
    expected = {
        "10.5281/zenodo.5197499": "FINITE_DATA_STUDIES.md",
        "10.5281/zenodo.10723401": "REPLAY_RESEARCH_INPUTS.md",
        "10.5281/zenodo.25215730": "EXPERIMENTAL_METHODS.md",
        "10.5281/zenodo.25215737": "EXPERIMENTAL_METHODS.md",
        "10.4121/uuid:6e19e9b2-4a2d-40b5-8dd3-a660bf3c0a31": "REPLAY_RESEARCH_INPUTS.md",
    }
    cff = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    datasets = cff.split("  - type: data")[1:]
    assert len(datasets) == len(expected)
    zenodo = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))
    assert {
        item["identifier"]
        for item in zenodo["related_identifiers"]
        if item["relation"] == "references" and item["resource_type"] == "dataset"
    } == expected.keys()
    notice = (ROOT / "NOTICE.md").read_text(encoding="utf-8")
    for doi, guide in expected.items():
        assert sum(f'doi: "{doi}"' in entry for entry in datasets) == 1
        source = f"https://doi.org/{doi}"
        assert source in notice and source in zenodo["description"]
        assert source in (ROOT / "docs" / guide).read_text(encoding="utf-8")


def test_public_text_omits_internal_revision_vocabulary() -> None:
    public_text = (
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "RCC_Quickstart.ipynb",
        ROOT / "quickstart.py",
        *(ROOT / "examples").glob("*.py"),
        *(ROOT / "docs").glob("*.md"),
        ROOT / "results" / "reference_report.md",
        ROOT / "src" / "rcc_refcert" / "cli.py",
        ROOT / "src" / "rcc_refcert" / "report.py",
    )
    internal_patterns = (
        re.compile(r"\brcc\s+v\d+\b"),
        re.compile(r"\bchinese\s+scientific-content\b"),
        re.compile(r"\bpublic\s+arxiv\s+record\b"),
        re.compile(r"\bearlier\s+revision\b"),
        re.compile(r"\bauthors\s+update\s+it\b"),
    )

    for path in public_text:
        text = path.read_text(encoding="utf-8").casefold()
        for pattern in internal_patterns:
            assert pattern.search(text) is None, (
                f"internal revision language in {path.name}"
            )


def test_manuscript_alignment_is_explicit_and_scoped() -> None:
    for relative in ("README.md", "docs/PAPER_MAP.md"):
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert text.count("**Manuscript alignment.**") == 1
        alignment = re.search(
            r"^> \*\*Manuscript alignment\.\*\*.*(?:\n>.*)*", text, flags=re.MULTILINE
        )
        assert alignment is not None
        prose = " ".join(re.sub(r"(?m)^>\s*", "", alignment.group()).split())
        assert "Section and equation numbers follow [version 5" in prose
        assert "(https://arxiv.org/abs/2509.18205v5)" in prose
        assert (
            "reference report cites [version 4](https://arxiv.org/abs/2509.18205v4)"
            in prose
        )


def test_paper_and_experimental_data_links() -> None:
    zenodo = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))
    paper = "https://arxiv.org/abs/2509.18205v5"
    assert paper in (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    for text in (
        (ROOT / "README.md").read_text(encoding="utf-8"),
        (ROOT / "docs/PYPI.md").read_text(encoding="utf-8"),
        zenodo["description"],
    ):
        heading = "Paper and experimental data"
        assert text.count(heading) == 1
        links = next(line for line in text.splitlines() if heading in line)
        assert paper in links and "#reference-cases" in links
        assert "10.5281/zenodo.25215730" in links
        assert "10.5281/zenodo.25215737" in links
        assert "/blob/v0.5.0/docs/PAPER_MAP.md" not in text
        assert "/blob/v0.5.0/README.md#reference-cases" not in text


def test_github_markdown_avoids_known_unsupported_math_syntax() -> None:
    public_documents = (
        ROOT / "README.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "RCC_Quickstart.ipynb",
        *(ROOT / "docs").glob("*.md"),
        ROOT / "results" / "reference_report.md",
    )
    unsupported = (r"\(", r"\[", r"\operatorname", r"\#", r"\,", r"\!")

    for path in public_documents:
        text = path.read_text(encoding="utf-8")
        for token in unsupported:
            assert token not in text, (
                f"GitHub-incompatible math token {token!r} in {path.name}"
            )


def test_github_math_avoids_html_tag_openers() -> None:
    # GitHub can drop the right side of an inequality such as "<M_5".
    for path in (ROOT / "README.md", *ROOT.glob("docs/*.md")):
        prose = re.sub(
            r"```.*?```|`[^`\n]*`",
            "",
            path.read_text(encoding="utf-8"),
            flags=re.DOTALL,
        )
        for formula in re.findall(r"\$\$.*?\$\$|\$[^$]+\$", prose, flags=re.DOTALL):
            assert not re.search(r"<[a-zA-Z]", formula), (path, formula)


def test_github_markdown_tables_have_consistent_column_counts() -> None:
    public_documents = (
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "NOTICE.md",
        *(ROOT / "docs").glob("*.md"),
        ROOT / "results" / "reference_report.md",
    )

    for path in public_documents:
        expected_cells = None
        for line_number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if line.startswith("|") and line.endswith("|"):
                cells = len(re.findall(r"(?<!\\)\|", line)) - 1
                if expected_cells is None:
                    expected_cells = cells
                assert cells == expected_cells, (
                    f"malformed Markdown table row in {path.name}:{line_number}"
                )
            else:
                expected_cells = None


def test_public_math_is_not_presented_as_source_code() -> None:
    rejected = {
        ROOT / "docs" / "PAPER_MAP.md": (
            "`c_{s,a}`",
            "`ell_{s,a}`",
            "`nu(s,a)`",
            "`Omega_0`",
            "`H(I-T)^(-1)`",
            "`X_x=J(W_x)`",
            "`C_n^*=2^n`",
        ),
        ROOT / "docs" / "CONVENTIONS.md": (
            "`2^(-ell)`",
            "`2^(-|p|)`",
            "`2^(-ell/2)`",
            "`(I-T)^(-1)`",
        ),
    }

    for path, tokens in rejected.items():
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            assert token not in text, f"unrendered mathematical source in {path.name}"


def test_public_complexity_framing_preserves_relationality() -> None:
    public_documents = (
        ROOT / "README.md",
        ROOT / "docs" / "SCIENTIFIC_SCOPE.md",
    )
    rejected_overstatements = (
        "not a property of the state",
        "property of a target together with a",
    )

    for path in public_documents:
        text = path.read_text(encoding="utf-8").casefold()
        assert "relational physical quantity" in text
        for statement in rejected_overstatements:
            assert statement not in text, (
                f"overstated intrinsic-property claim in {path.name}"
            )

    readme = (ROOT / "README.md").read_text(encoding="utf-8").casefold()
    assert (
        "rcc is a structure-fair, model-relative framework for defining and\n"
        "lower-bounding quantum circuit complexity"
    ) in readme


def test_end_to_end_docs_preserve_theorem_and_unit_hierarchy() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    paper_map = (ROOT / "docs" / "PAPER_MAP.md").read_text(encoding="utf-8")
    example = (ROOT / "docs" / "END_TO_END_EXAMPLE.md").read_text(encoding="utf-8")

    for text in (readme, paper_map, example):
        assert "Theorem 3.1" in text
        assert "st}_R" in text or "st_R" in text

    assert "docs/END_TO_END_EXAMPLE.md)" in readme
    assert "Appendix A" in paper_map and "Appendix A" in example
    assert "one-$" not in example
    assert r"D_{\max}^{0}(\rho\Vert\sigma_R)=\log_2 2=1." in example
    assert r"1\thinspace{\rm st}_R" in example
    assert "C_{\\rm opt}^{(0)}(\\rho;\\mathfrak M_R)\n\\ge\nF_{1,0}(1)\n=1." in example
    assert r"C_{\rm opt}^{(0)}(\rho;\mathfrak M_R)=1" in example


def test_public_exports_are_resolvable() -> None:
    for name in rcc_refcert.__all__:
        assert hasattr(rcc_refcert, name)

    assert {
        "Action",
        "FiniteControlModel",
        "audit_model",
        "audit_case",
        "audit_reference_suite",
        "get_case",
        "minimum_domination_constant",
        "verify_bellman_choi",
        "verify_reference_potential",
        "analyze_reference_gain_cost",
    } <= set(rcc_refcert.__all__)
