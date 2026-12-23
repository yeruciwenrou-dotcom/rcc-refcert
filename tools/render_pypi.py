"""Derive the package index description from the repository README."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "yeruciwenrou-dotcom/rcc-refcert"
FORMULAS = {
    r"1\thinspace\mathrm{st}_R = \log_2 \Gamma_R": "1 st_R = log₂ Γ_R",
    r"g_R = \log_2 \Gamma_R": "g_R = log₂ Γ_R",
    r"\Gamma_R": "Γ_R",
    r"|0^n\rangle": "|0ⁿ⟩",
    r"C_{R,A} = [\log_2 d_A - S(\rho_A)] / g_R": "`C_{R,A} = [log₂ d_A − S(ρ_A)] / g_R`",
    r"\mathrm{st}_R": "st_R",
}


def render(readme: str, version: str) -> str:
    """Link back to GitHub for navigation and spell out unsupported math."""
    ref = "HEAD" if "rc" in version else f"v{version}"
    root = f"https://github.com/{REPOSITORY}/blob/{ref}/"
    raw = f"https://raw.githubusercontent.com/{REPOSITORY}/{ref}/"

    def figure(match):
        # The published v0.5.0 tree predates the Baihua figure.
        if (
            version == "0.5.0"
            and match[2] == "docs/assets/baihua-stabilizer-checks.png"
        ):
            return ""
        return f"{match[1]}({raw}{match[2]}){match[3]}"

    def link(match):
        target = match[1]
        if target.startswith(("https://", "http://")):
            return match[0]
        if target.startswith("#"):
            target = f"README.md{target}"
        # These guides track the paper published after the 0.5.0 release.
        if version == "0.5.0" and target.partition("#")[0] in {
            "docs/END_TO_END_EXAMPLE.md",
            "docs/EXPERIMENTAL_METHODS.md",
            "docs/FINITE_DATA_STUDIES.md",
            "docs/PAPER_MAP.md",
            "docs/SCIENTIFIC_SCOPE.md",
            "docs/TERMINAL_BOUNDS.md",
            "RCC_Quickstart.ipynb",
        }:
            return f"](https://github.com/{REPOSITORY}/blob/main/{target})"
        if version == "0.5.0" and target == "README.md#reference-cases":
            return f"](https://github.com/{REPOSITORY}/blob/main/{target})"
        return f"]({root}{target})"

    def formula(match):
        expr = match[1]
        if expr not in FORMULAS:
            raise ValueError(f"Add a plain-text equivalent for {expr!r}")
        return FORMULAS[expr]

    # Leave executable examples and their shell syntax untouched.
    parts = re.split(
        r"(^```[^\n]*\n.*?^```[ \t]*$)", readme, flags=re.MULTILINE | re.DOTALL
    )
    for index in range(0, len(parts), 2):
        text = re.sub(r'^<a id="[^"]+"></a>\n+', "", parts[index], flags=re.MULTILINE)
        text = re.sub(
            r"(!\[[^\]\n]*\])\((docs/assets/[^)\s]+)\)((?:\n\n)?)", figure, text
        )
        text = re.sub(r"\]\(([^)\s]+)\)", link, text)
        parts[index] = re.sub(r"\$([^$\n]+)\$", formula, text)
    return "".join(parts)


if __name__ == "__main__":
    version = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))["version"]
    source = (ROOT / "README.md").read_text(encoding="utf-8")
    (ROOT / "docs" / "PYPI.md").write_text(render(source, version), encoding="utf-8")
