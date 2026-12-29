"""``tdw analyze`` - discover and report on a database schema."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Optional

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from test_data_workbench.adaptation.schema_analyzer import (
    SchemaAnalyzer,
    SchemaDiscoveryError,
    discovery_problem,
)
from test_data_workbench.core.identifiers import printable
from test_data_workbench.core.models import SchemaInfo

console = Console()


def shown(name: str) -> str:
    """A database name, safe to print: no control characters and no Rich markup."""
    return escape(printable(name))


def add_subparser(subparsers: "argparse._SubParsersAction") -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "analyze",
        help="Analyze a database schema and report tables, relationships, and business rules",
    )
    parser.add_argument("connection", help="Database connection string (SQLAlchemy URL)")
    parser.add_argument(
        "--format",
        choices=["table", "json", "summary"],
        default="table",
        help="Output format (default: table)",
    )
    parser.add_argument("--output", "-o", help="Save results to a file")
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help=(
            "Reflect table structure only (columns, keys, types) via SQLAlchemy "
            "inspection - issue zero SQL statements against table row data. "
            "Row counts are reported as unknown and data-derived pattern "
            "detection is skipped."
        ),
    )
    parser.add_argument("--schema", help="Database schema to read, if not the default one")
    parser.set_defaults(func=_run)
    return parser


def _run(args: argparse.Namespace) -> int:
    try:
        asyncio.run(analyze_schema(args.connection, args.output, args.format, args.metadata_only, args.schema))
    except SchemaDiscoveryError as e:
        console.print(f"[bold red]Analysis failed:[/bold red] {shown(str(e))}")
        return 1
    return 0


async def analyze_schema(connection_string: str, output_file: Optional[str] = None,
                          format: str = "table", metadata_only: bool = False,
                          schema: Optional[str] = None) -> SchemaInfo:
    """Analyze a database schema and display the results."""

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        # Not stdout, which may be going to a program that reads JSON.
        console=console if format != "json" else Console(stderr=True),
    ) as progress:
        task = progress.add_task("Connecting to database...", total=None)

        try:
            analyzer = SchemaAnalyzer()
            description = (
                "Analyzing schema structure (metadata only)..."
                if metadata_only else "Analyzing schema structure..."
            )
            progress.update(task, description=description)
            schema_info = await analyzer.analyze_production_schema(
                connection_string, metadata_only=metadata_only, schema=schema
            )
            progress.remove_task(task)
        except Exception:
            progress.remove_task(task)
            raise

    problem = discovery_problem(schema_info)
    if problem:
        raise SchemaDiscoveryError(problem)

    if format == "table":
        display_table_format(schema_info)
    elif format == "json":
        display_json_format(schema_info, output_file)
    elif format == "summary":
        display_summary_format(schema_info)

    if output_file and format != "json":
        save_analysis_results(schema_info, output_file)

    # JSON output carries the same list, and must stay parseable.
    if format != "json":
        print_skipped_tables(schema_info, console)

    return schema_info


def print_skipped_tables(schema_info: SchemaInfo, target: Console) -> None:
    """Warn about tables that were left out because they could not be read."""
    skipped = schema_info.analysis_metadata.get("skipped_tables")
    if skipped:
        target.print(f"[bold yellow]Left out, because they could not be read:[/bold yellow] {shown(', '.join(skipped))}")


def display_table_format(schema_info: SchemaInfo) -> None:
    """Display results in formatted tables."""

    metadata_only = bool(schema_info.analysis_metadata.get("metadata_only"))
    mode_line = "\nMode: metadata-only (no row data accessed)" if metadata_only else ""

    console.print(Panel(
        f"[bold green]Analysis complete[/bold green]\n"
        f"Database: {shown(schema_info.database_name)}\n"
        f"Tables: {len(schema_info.tables)}\n"
        f"Relationships: {len(schema_info.relationships)}"
        f"{mode_line}",
        title="Schema Analysis Results",
    ))

    table = Table(title="Discovered Tables")
    table.add_column("Table Name", style="cyan")
    table.add_column("Entity Type", style="magenta")
    table.add_column("Columns", justify="right", style="green")
    table.add_column("Estimated Rows", justify="right", style="yellow")

    for table_info in schema_info.tables:
        row_count = table_info.row_count
        table.add_row(
            shown(table_info.name),
            table_info.entity_type.value,
            str(len(table_info.columns)),
            str(row_count) if row_count is not None else "Unknown",
        )

    console.print(table)

    if schema_info.pii_columns:
        pii_table = Table(title="Potential PII columns (name-based heuristic)")
        pii_table.add_column("Table", style="cyan")
        pii_table.add_column("Column", style="magenta")
        pii_table.add_column("Category", style="yellow")

        for pii in schema_info.pii_columns:
            pii_table.add_row(shown(pii.table), shown(pii.column), pii.category)

        console.print(pii_table)

    if schema_info.relationships:
        rel_table = Table(title="Detected Relationships")
        rel_table.add_column("From Table", style="cyan")
        rel_table.add_column("To Table", style="magenta")
        rel_table.add_column("Type", style="green")
        rel_table.add_column("Confidence", style="yellow")

        for rel in schema_info.relationships:
            rel_table.add_row(
                shown(rel.from_table),
                shown(rel.to_table),
                rel.relationship_type,
                f"{rel.strength:.1%}",
            )

        console.print(rel_table)

    if schema_info.business_rules:
        console.print("\n[bold yellow]Business rules detected:[/bold yellow]")
        for rule in schema_info.business_rules:
            console.print(f"  - {shown(rule.description)} (confidence: {rule.confidence:.1%})")

    console.print(Panel(
        "[bold green]Next steps:[/bold green]\n"
        "1. Generate test data: [cyan]tdw deploy <connection>[/cyan]\n"
        "2. Check a generator after editing it: [cyan]tdw validate <file>[/cyan]",
        title="Recommendations",
    ))


def display_json_format(schema_info: SchemaInfo, output_file: Optional[str]) -> None:
    """Display results in JSON format."""

    result = {
        "database_name": schema_info.database_name,
        "analysis_metadata": schema_info.analysis_metadata,
        "tables": [
            {
                "name": table.name,
                "entity_type": table.entity_type.value,
                "column_count": len(table.columns),
                "estimated_rows": table.row_count,
                "columns": [
                    {
                        "name": col.name,
                        "data_type": col.data_type,
                        "nullable": col.nullable,
                        "is_primary_key": col.is_primary_key,
                        "is_foreign_key": col.is_foreign_key,
                    }
                    for col in table.columns
                ],
            }
            for table in schema_info.tables
        ],
        "relationships": [
            {
                "from_table": rel.from_table,
                "to_table": rel.to_table,
                "from_column": rel.from_column,
                "to_column": rel.to_column,
                "relationship_type": rel.relationship_type,
                "strength": rel.strength,
            }
            for rel in schema_info.relationships
        ],
        "business_rules": [
            {
                "rule_id": rule.rule_id,
                "description": rule.description,
                "rule_type": rule.rule_type,
                "confidence": rule.confidence,
                "affected_columns": rule.affected_columns,
            }
            for rule in schema_info.business_rules
        ],
        "pii_columns": [
            {
                "table": pii.table,
                "column": pii.column,
                "category": pii.category,
            }
            for pii in schema_info.pii_columns
        ],
    }

    if output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        console.print(f"[green]Results saved to {escape(output_file)}[/green]")
    else:
        # Not through Rich, which would wrap long lines and interpret brackets.
        sys.stdout.write(json.dumps(result, indent=2) + "\n")


def display_summary_format(schema_info: SchemaInfo) -> None:
    """Display concise summary format."""

    entity_counts: dict[str, int] = {}
    for table in schema_info.tables:
        entity_type = table.entity_type.value
        entity_counts[entity_type] = entity_counts.get(entity_type, 0) + 1

    console.print(f"[bold]{shown(schema_info.database_name)} analysis summary[/bold]")
    console.print(f"Tables: {len(schema_info.tables)}")
    console.print(f"Relationships: {len(schema_info.relationships)}")
    console.print(f"Business rules: {len(schema_info.business_rules)}")
    console.print("\nEntity types:")
    for entity_type, count in entity_counts.items():
        console.print(f"  {entity_type}: {count} tables")


def save_analysis_results(schema_info: SchemaInfo, output_file: str) -> None:
    """Save analysis results for later use."""

    import yaml

    result = {
        "analysis_results": {
            "database_name": schema_info.database_name,
            "tables_analyzed": len(schema_info.tables),
            "relationships_found": len(schema_info.relationships),
        },
        "entity_mapping": {
            table.name: table.entity_type.value
            for table in schema_info.tables
        },
        "suggested_generators": sorted(set(
            table.entity_type.value for table in schema_info.tables
            if table.entity_type.value != "unknown"
        )),
    }

    with open(output_file, "w", encoding="utf-8") as f:
        yaml.safe_dump(result, f, default_flow_style=False, allow_unicode=True)

    console.print(f"[green]Analysis saved to {escape(output_file)}[/green]")
