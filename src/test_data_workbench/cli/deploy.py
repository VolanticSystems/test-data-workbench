"""``tdw deploy`` - analyze a schema and generate generators, configs, and templates."""

from __future__ import annotations

import argparse
import asyncio
import time
from typing import Optional

from rich.console import Console
from rich.live import Live
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
from test_data_workbench.core.models import AdaptationResult

from ._seeding import seed_generation
from .analyze import print_skipped_tables, shown

console = Console()


def add_subparser(subparsers: "argparse._SubParsersAction") -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "deploy",
        help="Analyze a schema and write generators, configuration, and templates",
    )
    parser.add_argument("connection", help="Database connection string (SQLAlchemy URL)")
    parser.add_argument(
        "--output", "-o", default="generated",
        help="Output directory (default: generated)",
    )
    parser.add_argument(
        "--target-time", "-t", type=int, default=90,
        help="Target time in seconds for the deployment phases (default: 90)",
    )
    parser.add_argument(
        "--seed", type=int, default=None,
        help="Seed Python's random and Faker for deterministic, reproducible output",
    )
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help=(
            "Reflect table structure only (columns, keys, types) via SQLAlchemy "
            "inspection - issue zero SQL statements against table row data during "
            "schema discovery. Row counts are reported as unknown."
        ),
    )
    parser.add_argument("--schema", help="Database schema to read, if not the default one")
    parser.add_argument("--force", action="store_true", help="Overwrite files that already exist")
    parser.set_defaults(func=_run)
    return parser


def _run(args: argparse.Namespace) -> int:
    seed_generation(args.seed)
    success = asyncio.run(deploy(args.connection, args.output, args.target_time, args.metadata_only,
                                 args.schema, args.force))
    return 0 if success else 1


def _print_list(title: str, items: list, limit: int = 10) -> None:
    if not items:
        return
    console.print(f"\n[bold yellow]{title}:[/bold yellow]")
    for item in items[:limit]:
        console.print(f"  - {shown(item)}")
    if len(items) > limit:
        console.print(f"  and {len(items) - limit} more")


async def deploy(connection_string: str, output_dir: str, target_time: int = 90,
                  metadata_only: bool = False, schema: Optional[str] = None, force: bool = False) -> bool:
    """Run the full analyze -> generate -> template pipeline with live progress."""

    mode_line = "\n[yellow]Mode:[/yellow] metadata-only (no row data accessed)" if metadata_only else ""
    console.print(Panel(
        f"[yellow]Target time:[/yellow] {target_time}s\n"
        f"[cyan]Output directory:[/cyan] {output_dir}"
        f"{mode_line}",
        title="Deployment",
    ))

    start_time = time.time()

    phases = {
        "Schema Discovery": {"target": 30, "status": "pending", "time": 0.0},
        "Generator Creation": {"target": 30, "status": "pending", "time": 0.0},
        "Template Generation": {"target": 30, "status": "pending", "time": 0.0},
    }

    def render_phase_table(elapsed: float = 0.0) -> Table:
        table = Table(title=f"Elapsed: {elapsed:.1f}s / Target: {target_time}s")
        table.add_column("Phase", style="cyan")
        table.add_column("Target", justify="center", style="yellow")
        table.add_column("Status", justify="center")
        table.add_column("Time", justify="right", style="green")

        status_color = {"done": "green", "running": "yellow", "over": "red", "failed": "red", "pending": "white"}
        for phase_name, info in phases.items():
            color = status_color.get(info["status"], "white")
            table.add_row(
                phase_name,
                f"{info['target']}s",
                f"[{color}]{info['status']}[/{color}]",
                f"{info['time']:.1f}s" if info["time"] > 0 else "-",
            )
        return table

    with Live(render_phase_table(), refresh_per_second=4, console=console) as live:
        try:
            adapter = RapidAdapter()

            phases["Schema Discovery"]["status"] = "running"
            live.update(render_phase_table(time.time() - start_time))

            result: AdaptationResult = await adapter.analyze_and_adapt(
                connection_string, output_dir, metadata_only=metadata_only, schema=schema, force=force
            )

            phase_times = getattr(adapter, "phase_times", {})
            for phase_name, phase_key in [
                ("Schema Discovery", "schema_discovery"),
                ("Generator Creation", "generator_creation"),
                ("Template Generation", "template_generation"),
            ]:
                if phase_key in phase_times:
                    phases[phase_name]["time"] = phase_times[phase_key]
                    phases[phase_name]["status"] = (
                        "done" if phase_times[phase_key] <= phases[phase_name]["target"] else "over"
                    )

            if not result.success:
                unfinished = next((p for p in phases.values() if p["status"] in ("running", "pending")), None)
                if unfinished:
                    unfinished["status"] = "failed"

            total_time = time.time() - start_time
            live.update(render_phase_table(total_time))

        except Exception as e:
            console.print(Panel(
                f"[bold red]{escape(str(e))}[/bold red]\nCheck the connection string and try again.",
                title="Deployment failed",
                border_style="red",
            ))
            return False

    if result.success:
        status_word = "within" if total_time <= target_time else "over"
        console.print(Panel(
            f"[bold green]Deployment finished {status_word} target[/bold green]\n"
            f"Completed in {total_time:.1f} seconds\n"
            f"Generators: {len(result.generated_code)}\n"
            f"Templates: {len(result.templates)}\n"
            f"Configs: {len(result.config_files)}",
            title="Deployment complete",
            border_style="green" if status_word == "within" else "yellow",
        ))

        if result.constraint_check_summary:
            console.print(result.constraint_check_summary)
        print_skipped_tables(result.schema_info, console)
        _print_list("Needs attention", result.violations)
        _print_list("Notes", result.warnings)

        console.print("\n[bold green]Next steps:[/bold green]")
        console.print(f"1. Generate linked data for all tables: [cyan]python {escape(output_dir)}/generate.py[/cyan]")
        console.print(f"2. Check a generator after editing it: [cyan]tdw validate {escape(output_dir)}/generators/<file>.py[/cyan]")

        return True

    console.print(Panel(
        f"[bold red]Deployment failed[/bold red]\n"
        f"Time: {total_time:.1f} seconds",
        title="Failure",
        border_style="red",
    ))

    if result.errors:
        console.print("\n[bold red]Errors:[/bold red]")
        for error in result.errors:
            console.print(f"  - {shown(error)}")

    return False
