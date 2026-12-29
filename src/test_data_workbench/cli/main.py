"""Thin argparse dispatcher for the ``tdw`` command-line entry point."""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import PackageNotFoundError, version
from typing import Optional, Sequence

PROG_NAME = "tdw"


def _package_version() -> str:
    """Resolve the installed package version, falling back to the source tree."""
    try:
        return version("test-data-workbench")
    except PackageNotFoundError:
        from test_data_workbench import __version__

        return __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser and register every subcommand."""
    # Imported lazily so that `tdw --version` stays fast and side-effect free.
    from . import analyze, deploy, demo, validate

    parser = argparse.ArgumentParser(
        prog=PROG_NAME,
        description="Test Data Workbench - schema-adaptive test data generator. "
        "Point it at a database, get realistic relational test data back.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{PROG_NAME} {_package_version()}",
    )

    subparsers = parser.add_subparsers(dest="command", metavar="command")

    analyze.add_subparser(subparsers)
    deploy.add_subparser(subparsers)
    validate.add_subparser(subparsers)
    demo.add_subparser(subparsers)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    # A character the terminal cannot show must not stop the program.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    parser = build_parser()
    args = parser.parse_args(argv)

    if not getattr(args, "command", None):
        parser.print_help()
        return 1

    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nCancelled by user.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
