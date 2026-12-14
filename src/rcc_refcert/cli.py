from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

from . import __version__
from ._build_identity import REVISION
from .audit import audit_case, audit_reference_suite
from .cases import CASES, case_names, get_case
from .metadata import source_revision_from_environment
from .render import (
    case_payload,
    cases_payload,
    format_case,
    format_case_list,
    format_suite,
    reference_payload_matches,
    reference_payload_text_matches,
    suite_payload,
)
from .report import build_reference_report, write_reference_report

_BUNDLED_CHECK = object()
_BUNDLED_REFERENCE_DIRECTORY = "reference_data"
_BUNDLED_REPORT_NAME = "reference_report.md"
_BUNDLED_DATA_NAME = "reference_suite.json"


def _bundled_reference_text(name: str) -> str:
    return (
        resources.files("rcc_refcert")
        .joinpath(_BUNDLED_REFERENCE_DIRECTORY)
        .joinpath(name)
        .read_text(encoding="utf-8")
    )


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def _nonnegative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be nonnegative")
    return parsed


def _positive_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return parsed


def _add_numerical_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--max-depth",
        type=_positive_int,
        default=8,
        help="maximum action depth for checking the model realization identity (default: 8)",
    )
    parser.add_argument(
        "--truncation-steps",
        dest="max_transient_steps",
        type=_nonnegative_int,
        default=16,
        help=(
            "maximum number of transient continuations in the partial sum "
            "over terminating programs (default: 16)"
        ),
    )
    parser.add_argument(
        "--tolerance",
        type=_positive_float,
        default=1e-10,
        help="matrix tolerance and relative certificate-error budget (default: 1e-10)",
    )


def _add_format_argument(
    parser: argparse.ArgumentParser, *, json_success=False
) -> None:
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json"),
        default="text",
        help=(
            "Successful runs write JSON. Choose the error format (default: text)."
            if json_success
            else "output format (default: text)"
        ),
    )


def build_parser() -> argparse.ArgumentParser:
    from .guides import guide_directory

    guides = guide_directory()
    parser = argparse.ArgumentParser(
        prog="rcc-refcert",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Try a lower bound from synthetic final-state counts:\n"
            "  rcc-refcert bound template counts > counts.json\n"
            "  rcc-refcert bound counts counts.json\n\n"
            "The modeling guide is also designed for use with your own AI agent.\n"
            f"Researcher guide: {guides / 'AGENT_GUIDE.md'}\n"
            f"Model proof worksheet: {guides / 'MODEL_PROOF_OBLIGATION.md'}"
        ),
        description=(
            "Compute rigorous lower bounds on optimal quantum circuit complexity from "
            "final-state data in a structure-fair preparation model. Compare preparation "
            "costs, map complexity across subsystems, and verify reference certificates."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}"
        + (f" ({REVISION})" if len(REVISION) == 40 else ""),
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser(
        "guide", help="locate the offline guide to modeling and measurement design"
    )

    examples = commands.add_parser(
        "examples", help="list the bundled reference cases and their purpose"
    )
    _add_format_argument(examples)

    example = commands.add_parser(
        "example", help="analyze a bundled model and check its supplied certificates"
    )
    example.add_argument("name", choices=case_names(), help="stable case name")
    example.add_argument(
        "--details",
        action="store_true",
        help="show residuals, margins, and suggested codewords",
    )
    _add_format_argument(example)
    _add_numerical_arguments(example)

    reproduce = commands.add_parser(
        "reproduce", help="run the complete deterministic reference suite"
    )
    destination = reproduce.add_mutually_exclusive_group()
    destination.add_argument(
        "--output",
        type=Path,
        help="write the generated Markdown report to this explicit path",
    )
    destination.add_argument(
        "--check",
        nargs="?",
        type=Path,
        const=_BUNDLED_CHECK,
        metavar="PATH",
        help=(
            "compare the generated report with PATH or, when PATH is omitted, "
            "with the bundled reference report and data"
        ),
    )
    reproduce.add_argument(
        "--details",
        action="store_true",
        help="include individual case checks in JSON output",
    )
    _add_format_argument(reproduce)
    _add_numerical_arguments(reproduce)
    bound = commands.add_parser(
        "bound", help="compute and replay terminal-state cost bounds"
    )
    bound_commands = bound.add_subparsers(dest="bound_command", required=True)
    template = bound_commands.add_parser(
        "template",
        help="write a JSON input for a bound, sampling plan, or measurement protocol",
    )
    template.add_argument(
        "name",
        choices=(
            "spectrum",
            "counts",
            "protocol",
            "effect-counts",
            "task-counts",
            "task-reset",
            "paired",
            "stratified",
            "calibrated",
            "plan-tasks",
            "effect-protocol",
            "sample-plan",
            "binomial-counts",
            "model-proof",
            "model-proof-schema",
        ),
    )
    template.set_defaults(output_format="json", details=False)
    template.add_argument("--output", type=Path, help="save the JSON template")
    template.add_argument(
        "--overwrite", action="store_true", help="replace existing outputs atomically"
    )
    for name, help_text in (
        ("spectrum", "compute a lower bound from a complete exact spectrum"),
        (
            "counts",
            "analyze final-state counts for cost bounds, reset budgets, or event-rate comparisons",
        ),
        (
            "plan",
            "plan fixed-size binary measurements for a response or cost threshold",
        ),
        (
            "plan-tasks",
            "plan independent target and reference tasks for a paid reset budget",
        ),
        ("prepare-protocol", "freeze the measurement protocol before acquisition"),
        ("replay", "recompute and compare a saved scalar bound record"),
    ):
        command = bound_commands.add_parser(name, help=help_text, description=help_text)
        input_help = {
            "spectrum": "JSON request with the target spectrum and preparation model",
            "counts": "JSON request with the measurement protocol and observed counts",
            "plan-tasks": "JSON task plan with risks, tolerance, reset budget and optional response scenario",
            "plan": "JSON design request with the measurement protocol, threshold and target power",
            "prepare-protocol": "JSON measurement protocol or projector protocol request",
            "replay": "saved JSON bound record to recompute",
        }
        command.add_argument("input", type=Path, help=input_help[name])
        json_success = name in {"prepare-protocol", "replay"}
        command.add_argument(
            "--details",
            action="store_true",
            help=(
                "accepted for compatibility, leaves the report unchanged"
                if json_success or name in {"plan", "plan-tasks"}
                else "include calculation diagnostics"
            ),
        )
        command.add_argument(
            "--output", type=Path, help="save the report instead of printing it"
        )
        command.add_argument(
            "--overwrite",
            action="store_true",
            help="replace existing outputs atomically",
        )
        if name == "plan":
            command.add_argument(
                "--counts-request",
                type=Path,
                help="write a fillable request with the frozen plan and any prior reference observations",
            )
        if name == "counts":
            command.add_argument(
                "--plot",
                type=Path,
                help="export task responses or design contrasts to SVG",
            )
            command.add_argument(
                "--counts-csv",
                type=Path,
                help="read task_id, arm, bitstring, and count from CSV using the event and bit mapping in the request",
            )
            command.add_argument(
                "--defs-dir",
                type=Path,
                help="read local JSON definitions from this directory (builtin: selects a bundled definition)",
            )
            command.formatter_class = argparse.RawDescriptionHelpFormatter
            command.epilog = (
                "Integer lower bound from synthetic counts (one atomic slot):\n"
                "  rcc-refcert bound template counts > counts.json\n"
                "  rcc-refcert bound counts counts.json\n\n"
                "Task-level example with too little evidence to exclude the budget:\n"
                "  rcc-refcert bound template task-counts > batch.json\n"
                "  rcc-refcert bound counts batch.json --bundle batch.rccbundle\n"
                "  rcc-refcert bundle verify batch.rccbundle\n\n"
                "Exit 0 can include partial task results. Check analysis_state and\n"
                "evidence_layer in the task JSON before using a margin."
            )
            command.add_argument(
                "--bundle",
                type=Path,
                help="save the fixed-effect or task-observation evidence and inputs",
            )
        _add_format_argument(command, json_success=json_success)
    bundle = commands.add_parser(
        "bundle", help="inspect or verify a saved analysis, or scaffold the next batch"
    )
    bundle_commands = bundle.add_subparsers(dest="bundle_command", required=True)
    for name, help_text in (
        ("inspect", "check archive integrity and stored result consistency"),
        ("verify", "recompute the saved analysis and compare its results"),
    ):
        command = bundle_commands.add_parser(
            name, help=help_text, description=help_text
        )
        command.add_argument("input", type=Path, help="saved analysis bundle")
        command.add_argument("--output", type=Path, help="save JSON to a new file")
        command.add_argument(
            "--max-matrix-elements",
            type=_positive_int,
            default=1_048_576,
            help="maximum estimated matrix elements for model and certificate checks (default: 1048576)",
        )
        if name == "verify":
            command.add_argument(
                "--tolerance",
                type=_positive_float,
                default=None,
                help="override the stored error budget for a schema-1 certificate bundle",
            )
        _add_format_argument(command)
    scaffold = bundle_commands.add_parser(
        "scaffold-next", help="start a fresh batch from verified definitions"
    )
    scaffold.add_argument(
        "input", type=Path, help="a schema-6 task-count bundle to verify and reuse"
    )
    scaffold.add_argument(
        "--out",
        type=Path,
        required=True,
        help="new batch directory (must not already exist)",
    )
    _add_format_argument(scaffold)
    from .workflows.cli import add_commands

    add_commands(commands)
    return parser


def _dump_json(payload: dict[str, object]) -> None:
    print(
        json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
    )


def _run_reproduce(
    arguments: argparse.Namespace,
    parser: argparse.ArgumentParser,
    *,
    source_revision: str | None = None,
) -> int:
    suite = audit_reference_suite(
        max_depth=arguments.max_depth,
        max_transient_steps=arguments.max_transient_steps,
        tol=arguments.tolerance,
    )
    report_match: bool | None = None
    report_path: Path | str | None = None
    reference_match: bool | None = None
    reference_path: Path | str | None = None

    if arguments.output is not None:
        report_path = write_reference_report(arguments.output, suite)
    elif arguments.check is _BUNDLED_CHECK:
        report_path = f"package:{_BUNDLED_REFERENCE_DIRECTORY}/{_BUNDLED_REPORT_NAME}"
        report_match = _bundled_reference_text(
            _BUNDLED_REPORT_NAME
        ) == build_reference_report(suite)
        reference_path = f"package:{_BUNDLED_REFERENCE_DIRECTORY}/{_BUNDLED_DATA_NAME}"
        reference_match = reference_payload_text_matches(
            _bundled_reference_text(_BUNDLED_DATA_NAME), suite
        )
    elif arguments.check is not None:
        report_path = arguments.check
        if not report_path.is_file():
            parser.error(f"reference report not found: {report_path}")
        report_match = report_path.read_text(
            encoding="utf-8"
        ) == build_reference_report(suite)
        candidate = report_path.with_name("reference_suite.json")
        if candidate.is_file():
            reference_path = candidate
            reference_match = reference_payload_matches(candidate, suite)
        elif (
            report_path.resolve().name == _BUNDLED_REPORT_NAME
            and report_path.resolve().parent.name
            in {"results", _BUNDLED_REFERENCE_DIRECTORY}
        ):
            parser.error(f"structured reference result not found: {candidate}")

    if arguments.output_format == "json":
        payload = suite_payload(
            suite,
            detailed=arguments.details,
            source_revision=source_revision,
        )
        payload["report"] = {
            "path": str(report_path) if report_path is not None else None,
            "written": arguments.output is not None,
            "matches": report_match,
        }
        payload["reference_data"] = {
            "path": str(reference_path) if reference_path is not None else None,
            "matches": reference_match,
        }
        _dump_json(payload)
    else:
        print(format_suite(suite))
        if arguments.output is not None:
            print(f"\nReport written: {report_path}")
        elif arguments.check is not None:
            if reference_path is not None:
                label = "MATCH" if reference_match else "MISMATCH"
                print(f"\nReference data: {label} ({reference_path})")
            label = "MATCH" if report_match else "MISMATCH"
            prefix = "" if reference_path is not None else "\n"
            print(f"{prefix}Reference report: {label} ({report_path})")

    return (
        0
        if (
            suite.matches_reference_expectations
            and reference_match is not False
            and report_match is not False
        )
        else 1
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "guide":
        from .guides import guide_directory

        print(guide_directory() / "AGENT_GUIDE.md")
        return 0
    if arguments.command in {"cost", "window", "probe", "study"}:
        from .workflows.cli import run

        return run(arguments)
    if arguments.command == "bound":
        from .bounds.cli import run

        return run(arguments)
    if arguments.command == "bundle":
        from .bundle_cli import run

        return run(arguments)
    try:
        source_revision = (
            source_revision_from_environment()
            if arguments.output_format == "json"
            else None
        )
        if arguments.command == "examples":
            if arguments.output_format == "json":
                _dump_json(cases_payload(CASES, source_revision=source_revision))
            else:
                print(format_case_list(CASES))
            return 0

        if arguments.command == "example":
            result = audit_case(
                get_case(arguments.name),
                max_depth=arguments.max_depth,
                max_transient_steps=arguments.max_transient_steps,
                tol=arguments.tolerance,
            )
            if arguments.output_format == "json":
                _dump_json(
                    case_payload(
                        result,
                        detailed=arguments.details,
                        source_revision=source_revision,
                    )
                )
            else:
                print(format_case(result, detailed=arguments.details))
            return 0 if result.matches_expectations else 1

        return _run_reproduce(
            arguments,
            parser,
            source_revision=source_revision,
        )
    except (KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
