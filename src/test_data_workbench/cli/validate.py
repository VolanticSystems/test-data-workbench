"""``tdw validate`` - check the structure of generators and scenarios."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from test_data_workbench.core.identifiers import printable
from test_data_workbench.core.models import ValidationResult
from test_data_workbench.core.validators import TeamContributionValidator, is_scenario_file

console = Console()


def add_subparser(subparsers: "argparse._SubParsersAction") -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "validate",
        help="Check the structure of a generator (Python) or scenario (YAML)",
        description="Check the structure of a generator or scenario. The file is read, not run, unless --run is "
        "given. This finds mistakes; it is not a security review of untrusted code.",
    )
    parser.add_argument("file", help="File or directory to validate")
    parser.add_argument(
        "--check-all", action="store_true",
        help="Validate all generators and scenarios in a directory",
    )
    parser.add_argument(
        "--run", action="store_true",
        help="Also run each generator and check that it returns a row. Only for code you trust",
    )
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    parser.add_argument(
        "--format", choices=["detailed", "summary", "json"], default="detailed", help="Output format",
    )
    parser.set_defaults(func=_run)
    return parser


def _files_in(directory: Path) -> List[Path]:
    """Generators and scenarios below a directory; other Python and YAML files are not ours to judge."""
    found = []
    for path in sorted(directory.rglob("*")):
        if "__pycache__" in path.parts or not path.is_file():
            continue
        if path.suffix.lower() in (".yaml", ".yml") and is_scenario_file(path):
            found.append(path)
        elif path.suffix.lower() == ".py" and "generators" in path.resolve().parts:
            found.append(path)
    return found


def _run(args: argparse.Namespace) -> int:
    target = Path(args.file)
    if not target.exists():
        console.print(f"[red]File not found: {escape(str(target))}[/red]")
        return 1
    if target.is_dir() and not args.check_all:
        console.print("[red]That is a directory. Add --check-all to validate every file in it.[/red]")
        return 1

    files = _files_in(target) if target.is_dir() else [target]
    if not files:
        console.print(f"[yellow]No generators or scenarios found in {escape(str(target))}[/yellow]")
        return 1

    validator = TeamContributionValidator()
    results = [(path, validator.validate_full_contribution(path, run=args.run)) for path in files]
    passed = all(result.valid and not (args.strict and result.warnings) for _, result in results)

    if args.format == "json":
        output = [
            {
                "file": str(path),
                "valid": result.valid,
                "errors": result.errors,
                "warnings": result.warnings,
                "suggestions": result.suggestions,
            }
            for path, result in results
        ]
        sys.stdout.write(json.dumps(output if target.is_dir() else output[0], indent=2) + "\n")
    elif args.format == "summary":
        for path, result in results:
            console.print(f"{'OK  ' if result.valid else 'FAIL'}  {escape(str(path))}")
            for error in result.errors:
                console.print(f"        {escape(printable(error))}")
    else:
        for path, result in results:
            display_validation_results(path, result, args.run)
    return 0 if passed else 1


def display_validation_results(path: Path, result: ValidationResult, ran: bool = False) -> None:
    color = "green" if result.valid else "red"
    checked = "Structure checked, and run once" if ran else "Structure checked; the code was not run"
    console.print(Panel(
        f"[bold {color}]{'VALID' if result.valid else 'INVALID'}[/bold {color}]\n"
        f"File: [cyan]{escape(str(path))}[/cyan]\n{checked}",
        title="Validation Results",
    ))
    if result.errors or result.warnings or result.suggestions:
        table = Table()
        table.add_column("Type", style="bold")
        table.add_column("Message")
        for label, style, messages in (
            ("Error", "red", result.errors),
            ("Warning", "yellow", result.warnings),
            ("Suggestion", "blue", result.suggestions),
        ):
            for message in messages:
                table.add_row(f"[{style}]{label}[/{style}]", escape(printable(message)))
        console.print(table)
