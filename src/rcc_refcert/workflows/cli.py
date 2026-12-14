"""Installed workflows and explicit, atomic result delivery."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from importlib.resources import files
from itertools import combinations
from pathlib import Path
from unicodedata import normalize

from ..limits import ResourceLimitError, _resource_diagnostic
from .api import analyze_cost, compare_cost_results
from .bundles import save_workflow_bundle
from .core import (
    MAX_JSON_BYTES,
    BudgetError,
    InputError,
    WorkflowLimits,
    mapping,
    read_json,
)
from .gain import GainCertificateError
from .render import render_probe, render_workflow_result, validate_width
from .templates import load_workflow_template


def add_commands(commands):
    for name, help_text in (
        ("cost", "bound preparation cost and check complete programs"),
        (
            "window",
            "resolve complexity profiles across subsystems of pure and mixed states",
        ),
    ):
        parent = commands.add_parser(name, help=help_text, description=help_text)
        sub = parent.add_subparsers(dest="workflow_command", required=True)
        template = sub.add_parser("template", help="print an editable JSON request")
        if name == "cost":
            template.add_argument(
                "name", choices=("cyclic-reset", "algorithmic-cooling")
            )
        else:
            template.add_argument(
                "name",
                nargs="?",
                default="window-state",
                choices=(
                    "window-state",
                    "reference-series",
                    "pvm-counts",
                    "bell-ghz-counts",
                    "product-counts",
                    "retained-counts",
                ),
            )
            series = sub.add_parser(
                "import-series",
                help="read named arrays from an NPZ and print a portable reference-analysis request",
            )
            series.add_argument(
                "input",
                type=Path,
                help="NPZ containing kets or density matrices, coordinates and reference density",
            )
            series.add_argument(
                "spec",
                type=Path,
                help="JSON with array names, subsystem layout, windows and scale",
            )
            freeze = sub.add_parser(
                "prepare-protocol",
                help="freeze a complete PVM acquisition before collecting counts",
            )
            freeze.add_argument(
                "input",
                type=Path,
                help="one PVM acquisition protocol in JSON, e.g. batches[0].protocol from the pvm-counts template",
            )
        analyze_help = (
            "test which programs reach the target and report the available cost bounds"
            if name == "cost"
            else "analyze state series against global and reduced references, or bound window RCC from counts"
        )
        analyze = sub.add_parser("analyze", help=analyze_help, description=analyze_help)
        analyze.add_argument("input", type=Path, help="JSON analysis request")
        analyze.add_argument(
            "--bundle",
            type=Path,
            help="save complete inputs and results for independent verification",
        )
        analyze.add_argument(
            "--max-matrix-elements",
            type=int,
            help="override the working-element budget saved in the request",
        )
        analyze.add_argument(
            "--width",
            type=int,
            default=80,
            help="text line width, 40–240 columns (default: 80)",
        )
        _output_options(analyze)
        condition = " Requires computed trajectory windows." if name == "cost" else ""
        analyze.add_argument(
            "--plot",
            type=Path,
            help="Save window values as SVG, PNG or PDF with the plots extra."
            + condition,
        )
        analyze.add_argument(
            "--csv", type=Path, help="Save window quantities as CSV." + condition
        )
        if name == "window":
            analyze.epilog = (
                "A completed reference-series run may exit 0 with individual quantities "
                "unresolved. Check analysis_state and the status of each quantity."
            )
        if name == "cost":
            compare = sub.add_parser(
                "compare",
                help="compare feasible program costs and see how much a better program could save",
                description="Compare feasible program costs and see how much a better program could save.",
            )
            compare.add_argument(
                "inputs",
                type=Path,
                nargs="+",
                help="cost result JSON files; comparisons preserve full task identity",
            )
            compare.add_argument(
                "--width",
                type=int,
                default=80,
                help="text line width, 40–240 columns (default: 80)",
            )
            threshold = compare.add_mutually_exclusive_group()
            threshold.add_argument(
                "--additive-gap",
                help="test whether a program is within this many slots of optimal",
            )
            threshold.add_argument(
                "--multiplicative-factor",
                help="test whether a program costs at most this multiple of the optimum",
            )
            _output_options(compare)
    study = commands.add_parser(
        "study",
        help="bound graph-state preparation cost from counts or test cooling programs for optimality",
    )
    sub = study.add_subparsers(dest="workflow_command", required=True)
    template = sub.add_parser(
        "template", help="create editable study inputs with synthetic example counts"
    )
    template.add_argument("name", choices=("cluster", "cooling"))
    template.add_argument("--noise", help="cluster: phase-flip probability per qubit")
    template.add_argument(
        "--bath", help="cooling: ground-state probability of each fresh bath qubit"
    )
    template.add_argument(
        "--false-positive",
        help="cooling: probability of recording 0 when the target is 1",
    )
    template.add_argument(
        "--false-negative",
        help="cooling: probability of recording 1 when the target is 0",
    )
    template.add_argument(
        "--failure", help="sampling failure budget per measurement strategy"
    )
    template.add_argument(
        "--cycles",
        type=int,
        help="cooling: number of cycles in the target program (1–12)",
    )
    template.add_argument(
        "--shots",
        type=int,
        help="shots per color or cooling acquisition (the cluster Z control uses twice this count)",
    )
    analyze = sub.add_parser(
        "analyze", help="report what the counts and preparation model establish"
    )
    analyze.add_argument(
        "input", type=Path, help="study request with counts and acquisition protocols"
    )
    analyze.add_argument(
        "--bundle", type=Path, help="save the evidence for independent verification"
    )
    analyze.add_argument(
        "--max-matrix-elements",
        type=int,
        help="set the matrix-element budget for the analysis",
    )
    analyze.add_argument(
        "--max-dp-updates", type=int, help="set the cooling cost-bound update budget"
    )
    analyze.add_argument(
        "--width",
        type=int,
        default=80,
        help="text line width, 40–240 columns (default: 80)",
    )
    analyze.add_argument(
        "--csv",
        type=Path,
        help="export scientific quantities with units and interval endpoints",
    )
    _output_options(analyze)
    freeze = sub.add_parser(
        "prepare-protocol",
        help="freeze a study measurement and wire mapping before collecting counts",
    )
    freeze.add_argument(
        "input",
        type=Path,
        help="one study acquisition protocol in JSON, e.g. acquisitions.A.protocol from the cluster template",
    )
    convert = sub.add_parser(
        "import-counts",
        help="reorder raw counts or joint shots using an explicit register layout",
    )
    source = convert.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "input", nargs="?", type=Path, help="JSON counts or joint shots"
    )
    source.add_argument(
        "--example",
        choices=("ibm-vigo",),
        help="use packaged hardware counts and layout",
    )
    convert.add_argument(
        "layout", nargs="?", type=Path, help="layout for the input file"
    )
    probe = commands.add_parser(
        "probe", help="find and export executable research probes"
    )
    sub = probe.add_subparsers(dest="workflow_command", required=True)
    sub.add_parser("list", help="list installed probe questions")
    for name, help_text in (
        ("show", "show a probe's question, inputs, parameters and controls"),
        ("export", "print the probe's complete editable JSON request"),
    ):
        command = sub.add_parser(name, help=help_text, description=help_text)
        command.add_argument("probe_id", help="probe identifier from 'probe list'")
        if name == "show":
            command.add_argument(
                "--format",
                dest="output_format",
                choices=("text", "json"),
                default="text",
                help="readable summary or complete JSON record (default: text)",
            )
            command.add_argument(
                "--width", type=int, default=80, help="text width, 40–240 columns"
            )


def _output_options(parser):
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json", "markdown"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--output", type=Path, help="save the report to a file instead of printing it"
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace existing output files atomically",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="include evidence diagnostics and input identities",
    )


def _path_location(path):
    """Identify the existing ancestor and any remaining names on its filesystem."""
    path = Path(path).resolve()
    for ancestor in (path, *path.parents):
        try:
            status = ancestor.stat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        return ancestor, status, path.parts[len(ancestor.parts) :]
    raise FileNotFoundError(path)


def _same_location(left, right):
    parent, left_stat, left_names = left
    _, right_stat, right_names = right
    if not os.path.samestat(left_stat, right_stat) or len(left_names) != len(
        right_names
    ):
        return False
    if left_names == right_names:
        return True
    for a, b in zip(left_names, right_names):
        if normalize("NFD", a).casefold() != normalize("NFD", b).casefold():
            return False
    # Both outputs are new. Let the destination filesystem compare the spellings,
    # without creating anything at either requested path.
    with tempfile.TemporaryDirectory(prefix=".rcc-path-", dir=parent) as scratch:
        probe = Path(scratch).joinpath(*left_names)
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.touch()
        return Path(scratch).joinpath(*right_names).exists()


def validate_output_paths(sources, destinations):
    if not destinations:
        return
    destinations = [Path(p) for p in destinations if p is not None]
    for path in destinations:
        if path.exists() and not path.is_file():
            raise InputError(f"Output {path} must name a file.")
        parent = next((p for p in path.absolute().parents if p.exists()), None)
        if parent is not None and not parent.is_dir():
            raise InputError(f"Output parent {parent} must be a directory.")
        if parent is not None and not os.access(parent, os.W_OK | os.X_OK):
            raise InputError(f"Output parent {parent} must be writable.")
    outputs = [(path, _path_location(path)) for path in destinations]
    for source in sources:
        src = _path_location(source)
        for path, location in outputs:
            if _same_location(src, location):
                raise InputError(
                    f"Output {path} would replace input {source}. Choose a different output path."
                )
    for (first, left), (second, right) in combinations(outputs, 2):
        if (
            first.resolve() in second.resolve().parents
            or second.resolve() in first.resolve().parents
        ):
            raise InputError(
                "One output file would have to be a directory for another output."
            )
        if _same_location(left, right):
            raise InputError(
                f"Outputs {first} and {second} would use the same file. Choose distinct output paths."
            )


def write_atomic(path, content, *, overwrite=False):
    destination = Path(path)
    if destination.exists() and not overwrite:
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=".rcc-output-", suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _read_request(path, *, document=False, pvm_protocol=False):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_JSON_BYTES + 1)
    parsed = read_json(data, document=document)
    if (
        pvm_protocol
        or isinstance(parsed, dict)
        and parsed.get("schema")
        in ("rcc-refcert.pvm-windows", "rcc-refcert.finite-study")
    ):
        # Keep numeric JSON tokens exact after the bounded, duplicate-key-aware preflight.
        from decimal import Decimal

        from ..bounds.contracts import json_ready

        exact = json.loads(data, parse_float=Decimal)
        if (
            isinstance(parsed, dict)
            and parsed.get("schema") == "rcc-refcert.finite-study"
        ):
            from .core import json_value

            return json_value(exact)
        return json_ready(exact)
    return parsed


def _delivery_failed(result, name, path, exc):
    result.setdefault("delivery", {})[name] = {
        "state": "failed",
        "path": str(path),
        "reason": str(exc),
    }
    if result.get("execution", {}).get("state") != "partial":
        result["execution"] = {"state": "partial", "reason": f"{name}_write_failed"}


def run(arguments):
    run_id = uuid.uuid4().hex
    series_request = (
        arguments.command == "window" and arguments.workflow_command == "import-series"
    )
    try:
        if (
            arguments.command == "window"
            and arguments.workflow_command == "import-series"
        ):
            from .reference_npz import reference_series_from_npz

            spec = _read_request(arguments.spec)
            print(
                json.dumps(
                    reference_series_from_npz(
                        arguments.input, **mapping(spec, "series spec")
                    ),
                    allow_nan=False,
                )
            )
            return 0
        if (
            arguments.command == "study"
            and arguments.workflow_command == "import-counts"
        ):
            from .readouts import import_readout

            if arguments.example:
                if arguments.layout is not None:
                    raise InputError("the packaged example supplies its own layout")
                data_dir = files(__package__).joinpath("data")
                counts = read_json(
                    data_dir.joinpath("ibm_vigo_counts.json").read_bytes()
                )
                layout = read_json(
                    data_dir.joinpath("ibm_vigo_layout.json").read_bytes()
                )
            else:
                if arguments.layout is None:
                    raise InputError("supply a layout file alongside the input file")
                counts = _read_request(arguments.input)
                layout = _read_request(arguments.layout)
            print(json.dumps(import_readout(counts, layout), indent=2))
            return 0
        if arguments.command == "study" and arguments.workflow_command == "template":
            from .studies import study_template

            params = {
                k: getattr(arguments, k)
                for k in (
                    "noise",
                    "bath",
                    "cycles",
                    "shots",
                    "false_positive",
                    "false_negative",
                    "failure",
                )
                if getattr(arguments, k) is not None
            }
            print(json.dumps(study_template(arguments.name, **params), indent=2))
            return 0
        if arguments.workflow_command == "template":
            print(
                json.dumps(
                    load_workflow_template(arguments.name), ensure_ascii=False, indent=2
                )
            )
            return 0
        if arguments.workflow_command == "prepare-protocol":
            if arguments.command == "study":
                from .studies import prepare_study_protocol as prepare
            else:
                from .pvm import prepare_pvm_protocol as prepare

            protocol = _read_request(arguments.input, pvm_protocol=True)
            if isinstance(protocol, dict):
                if (
                    arguments.command == "study"
                    and protocol.get("schema") == "rcc-refcert.finite-study"
                ):
                    raise InputError(
                        "Supply one acquisition protocol. Extract acquisitions.<setting>.protocol "
                        "from the request, e.g. acquisitions.A.protocol for the cluster template."
                    )
                if (
                    arguments.command == "window"
                    and protocol.get("schema") == "rcc-refcert.pvm-windows"
                ):
                    raise InputError(
                        "Supply one PVM acquisition protocol. Extract batches[0].protocol "
                        "for the first acquisition, or select another batch by index."
                    )
            print(json.dumps(prepare(protocol), indent=2, ensure_ascii=False))
            return 0
        if arguments.command == "probe":
            from .probes import export_probe, list_probes, load_probe

            if arguments.workflow_command == "list":
                value = list_probes()
            elif arguments.workflow_command == "show":
                value = load_probe(arguments.probe_id)
                if arguments.output_format == "text":
                    print(render_probe(value, width=arguments.width), end="")
                    return 0
            else:
                value = export_probe(arguments.probe_id)
            print(json.dumps(value, ensure_ascii=False, indent=2))
            return 0
        destinations = [
            getattr(arguments, k, None) for k in ("output", "bundle", "plot", "csv")
        ]
        destinations = [p for p in destinations if p is not None]
        if arguments.output_format != "json":
            validate_width(arguments.width)
        if getattr(arguments, "plot", None) is not None:
            from .windows import validate_plot_path

            validate_plot_path(arguments.plot)
        sources = (
            arguments.inputs
            if arguments.workflow_command == "compare"
            else [arguments.input]
        )
        validate_output_paths(sources, destinations)
        for path in destinations:
            if path.exists() and not arguments.overwrite:
                raise FileExistsError(
                    f"{path}: already exists; select a new path or explicitly use --overwrite"
                )
        saved_outputs = {}
        if arguments.workflow_command == "compare":
            criterion = None
            if arguments.additive_gap is not None:
                criterion = {"additive_gap": arguments.additive_gap}
            elif arguments.multiplicative_factor is not None:
                criterion = {"multiplicative_factor": arguments.multiplicative_factor}
            result = compare_cost_results(
                [_read_request(p, document=True) for p in arguments.inputs],
                criterion=criterion,
            )
        else:
            request = _read_request(arguments.input)
            mapping(request, "analysis request")
            series_request = (
                request.get("schema") == "rcc-refcert.reference-analysis-request"
            )
            limits = None
            overrides = {
                name: getattr(arguments, name)
                for name in ("max_matrix_elements", "max_dp_updates")
                if getattr(arguments, name, None) is not None
            }
            if overrides:
                limits = WorkflowLimits.from_value(
                    {
                        **mapping(request.get("limits", {}), "limits"),
                        **overrides,
                    }
                )
            if arguments.command == "study":
                from .studies import analyze_study

                result = analyze_study(request, limits=limits)
                if arguments.csv is not None:
                    from .study_tables import study_table

                    try:
                        write_atomic(
                            arguments.csv,
                            study_table(result),
                            overwrite=arguments.overwrite,
                        )
                    except OSError as exc:
                        _delivery_failed(result, "csv", arguments.csv, exc)
                    else:
                        saved_outputs["csv"] = arguments.csv
            else:
                from .windows import analyze_windows, export_window_files

                if arguments.command == "cost":
                    result = analyze_cost(request, limits=limits)
                    windows = result.get("windows") or {}
                else:
                    result = windows = analyze_windows(request, limits=limits)
                if windows.get("kind") == "reference_analysis":
                    result = dict(
                        windows
                    )  # Keep file-delivery diagnostics outside the replayable science.
                for name, path in (("csv", arguments.csv), ("plot", arguments.plot)):
                    if path is None:
                        continue
                    if windows.get("kind") not in (
                        "window_analysis",
                        "pvm_windows",
                        "reference_analysis",
                    ):
                        _delivery_failed(
                            result,
                            name,
                            path,
                            "This cost request has no computed trajectory windows.",
                        )
                        continue
                    # Optional file delivery belongs to the parent run. Keep the nested scientific record intact.
                    view = {**windows} if windows is not result else result
                    try:
                        export_window_files(
                            view,
                            **{f"{name}_path": path},
                            overwrite=arguments.overwrite,
                        )
                    except (OSError, ValueError, RuntimeError) as exc:
                        _delivery_failed(result, name, path, exc)
                    else:
                        stop = view.get("execution", {}).get("reason") or ""
                        if name == "plot" and stop.startswith("optional_plot_"):
                            _delivery_failed(result, name, path, stop)
                        else:
                            saved_outputs[name] = path
            run_id = result["run_id"]
            if arguments.bundle is not None:
                try:
                    archive_result = (
                        windows
                        if result.get("kind") == "reference_analysis"
                        else result
                    )
                    save_workflow_bundle(
                        arguments.bundle,
                        request,
                        archive_result,
                        **({"limits": limits} if series_request else {}),
                        overwrite=arguments.overwrite,
                    )
                except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
                    # Delivery failure must not erase an already computed result.
                    _delivery_failed(result, "bundle", arguments.bundle, exc)
                else:
                    saved_outputs["bundle"] = arguments.bundle
        view = {
            "format": arguments.output_format,
            "details": arguments.details,
            "width": arguments.width,
        }
        if any(
            item["state"] == "failed" for item in result.get("delivery", {}).values()
        ):
            for name, path in saved_outputs.items():
                result["delivery"][name] = {"state": "saved", "path": str(path)}
        rendered = render_workflow_result(result, **view)
        if arguments.output is not None:
            try:
                write_atomic(arguments.output, rendered, overwrite=arguments.overwrite)
            except OSError as exc:
                _delivery_failed(result, "report", arguments.output, exc)
                for name, path in saved_outputs.items():
                    result["delivery"][name] = {"state": "saved", "path": str(path)}
                print(render_workflow_result(result, **view), end="")
                return 1
        else:
            print(rendered, end="")
        return (
            0
            if result.get("execution", {"state": "completed"})["state"] == "completed"
            and (
                result.get("kind") == "reference_analysis"
                or result.get("analysis_state") != "partial"
            )
            else 1
        )
    except KeyboardInterrupt:
        print(
            f"RCC workflow interrupted; run {run_id} did not complete.", file=sys.stderr
        )
        return 130
    except ResourceLimitError as exc:
        error = {
            "state": "resource_limited",
            "message": str(exc),
            "resource": exc.resource,
            "estimate": _resource_diagnostic(exc.estimate),
            "limit": _resource_diagnostic(exc.limit),
        }
        status = 1 if series_request else 3
    except BudgetError as exc:
        error = {"state": "resource_limited", "message": str(exc)}
        status = 1 if series_request else 3
    except GainCertificateError as exc:
        state = (
            "certificate_failed"
            if exc.diagnostic["outcome"] == "failed"
            else "invalid_input"
        )
        error = {"state": state, "message": str(exc), "gain_selection": exc.diagnostic}
        status = 1 if state == "certificate_failed" else 2
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        error = {"state": "invalid_input", "message": str(exc)}
        status = 2
    error.update(schema="rcc-refcert.workflow-error", schema_version=1, run_id=run_id)
    if getattr(arguments, "output_format", "text") == "json":
        print(json.dumps(error, ensure_ascii=False, indent=2))
    else:
        print(f"RCC {error['state']}: {error['message']}", file=sys.stderr)
    return status
