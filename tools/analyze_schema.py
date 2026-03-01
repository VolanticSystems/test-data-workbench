#!/usr/bin/env python3
"""Command-line schema analysis tool for rapid database discovery."""

import asyncio
import argparse
import sys
import json
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from adaptation.schema_analyzer import SchemaAnalyzer
from core.models import EntityType

console = Console()

async def analyze_schema(connection_string: str, output_file: str = None, 
                        format: str = "table", rapid: bool = True) -> None:
    """Analyze database schema and display results."""
    
    console.print("[bold blue]🔍 V4 Schema Analyzer[/bold blue]")
    console.print("=" * 50)
    
    # Progress indicator
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        
        task1 = progress.add_task("Connecting to database...", total=None)
        await asyncio.sleep(0.5)  # Show spinner briefly
        
        progress.update(task1, description="Analyzing schema structure...")
        
        try:
            analyzer = SchemaAnalyzer()
            schema_info = await analyzer.analyze_production_schema(connection_string)
            
            progress.update(task1, description="Processing results...")
            await asyncio.sleep(0.3)
            
            progress.remove_task(task1)
            
        except Exception as e:
            progress.remove_task(task1)
            console.print(f"[red]❌ Analysis failed: {e}[/red]")
            return
    
    # Display results
    if format == "table":
        display_table_format(schema_info)
    elif format == "json":
        display_json_format(schema_info, output_file)
    elif format == "summary":
        display_summary_format(schema_info)
    
    # Save results if requested
    if output_file and format == "table":
        save_analysis_results(schema_info, output_file)

def display_table_format(schema_info):
    """Display results in formatted tables."""
    
    # Header with database info
    console.print(Panel(
        f"[bold green]✅ Analysis Complete[/bold green]\n"
        f"Database: {schema_info.database_name}\n"
        f"Tables: {len(schema_info.tables)}\n"
        f"Relationships: {len(schema_info.relationships)}",
        title="Schema Analysis Results"
    ))
    
    # Tables overview
    table = Table(title="📊 Discovered Tables")
    table.add_column("Table Name", style="cyan")
    table.add_column("Entity Type", style="magenta")
    table.add_column("Columns", justify="right", style="green")
    table.add_column("Estimated Rows", justify="right", style="yellow")
    
    for table_info in schema_info.tables:
        entity_emoji = {
            EntityType.USER: "👤",
            EntityType.CUSTOMER: "🛍️",
            EntityType.PRODUCT: "📦",
            EntityType.ORDER: "🛒",
            EntityType.REVIEW: "⭐",
            EntityType.CATEGORY: "🏷️",
            EntityType.INVENTORY: "📋",
            EntityType.PAYMENT: "💳",
            EntityType.SHIPPING: "🚚",
            EntityType.ANALYTICS: "📈"
        }.get(table_info.entity_type, "❓")
        
        table.add_row(
            table_info.name,
            f"{entity_emoji} {table_info.entity_type.value}",
            str(len(table_info.columns)),
            str(table_info.row_count) if table_info.row_count > 0 else "Unknown"
        )
    
    console.print(table)
    
    # Relationships table
    if schema_info.relationships:
        rel_table = Table(title="🔗 Detected Relationships")
        rel_table.add_column("From Table", style="cyan")
        rel_table.add_column("To Table", style="magenta")
        rel_table.add_column("Type", style="green")
        rel_table.add_column("Confidence", style="yellow")
        
        for rel in schema_info.relationships:
            rel_table.add_row(
                rel.from_table,
                rel.to_table,
                rel.relationship_type,
                f"{rel.strength:.1%}"
            )
        
        console.print(rel_table)
    
    # Business rules
    if schema_info.business_rules:
        console.print("\n[bold yellow]📋 Business Rules Detected:[/bold yellow]")
        for rule in schema_info.business_rules:
            console.print(f"  • {rule.description} (confidence: {rule.confidence:.1%})")
    
    # Next steps recommendations
    console.print(Panel(
        "[bold green]🎯 Next Steps:[/bold green]\n"
        "1. Generate test data generators: [cyan]python tools/create_generators.py[/cyan]\n"
        "2. Create team templates: [cyan]python tools/team_setup.py[/cyan]\n"
        "3. Rapid deployment: [cyan]python tools/rapid_deploy.py[/cyan]",
        title="Recommendations"
    ))

def display_json_format(schema_info, output_file):
    """Display results in JSON format."""
    
    # Convert to serializable format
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
                        "is_foreign_key": col.is_foreign_key
                    }
                    for col in table.columns
                ]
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
                "strength": rel.strength
            }
            for rel in schema_info.relationships
        ],
        "business_rules": [
            {
                "rule_id": rule.rule_id,
                "description": rule.description,
                "rule_type": rule.rule_type,
                "confidence": rule.confidence,
                "affected_columns": rule.affected_columns
            }
            for rule in schema_info.business_rules
        ]
    }
    
    if output_file:
        with open(output_file, 'w') as f:
            json.dump(result, f, indent=2)
        console.print(f"[green]✅ Results saved to {output_file}[/green]")
    else:
        console.print(json.dumps(result, indent=2))

def display_summary_format(schema_info):
    """Display concise summary format."""
    
    entity_counts = {}
    for table in schema_info.tables:
        entity_type = table.entity_type.value
        entity_counts[entity_type] = entity_counts.get(entity_type, 0) + 1
    
    console.print(f"[bold]📊 {schema_info.database_name} Analysis Summary[/bold]")
    console.print(f"Tables: {len(schema_info.tables)}")
    console.print(f"Relationships: {len(schema_info.relationships)}")
    console.print(f"Business Rules: {len(schema_info.business_rules)}")
    console.print("\nEntity Types:")
    for entity_type, count in entity_counts.items():
        console.print(f"  {entity_type}: {count} tables")

def save_analysis_results(schema_info, output_file):
    """Save analysis results for later use."""
    
    # Save in YAML format for team use
    import yaml
    
    result = {
        'analysis_results': {
            'database_name': schema_info.database_name,
            'timestamp': schema_info.analysis_metadata.get('timestamp', ''),
            'tables_analyzed': len(schema_info.tables),
            'relationships_found': len(schema_info.relationships)
        },
        'entity_mapping': {
            table.name: table.entity_type.value
            for table in schema_info.tables
        },
        'suggested_generators': list(set(
            table.entity_type.value for table in schema_info.tables
            if table.entity_type != EntityType.UNKNOWN
        )),
        'team_assignments': {
            'beginner': [t.name for t in schema_info.tables if t.entity_type in [EntityType.USER, EntityType.PRODUCT]],
            'intermediate': [t.name for t in schema_info.tables if len(t.relationships) > 0],
            'advanced': [t.name for t in schema_info.tables if t.entity_type == EntityType.UNKNOWN]
        }
    }
    
    with open(output_file, 'w') as f:
        yaml.dump(result, f, default_flow_style=False)
    
    console.print(f"[green]💾 Analysis saved to {output_file}[/green]")

def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="V4 Schema Analyzer - Rapid database discovery for test data generation",
        epilog="""
Examples:
  python tools/analyze_schema.py postgres://user:pass@host:5432/db
  python tools/analyze_schema.py --format json --output schema.json postgres://...
  python tools/analyze_schema.py --summary postgres://...
        """
    )
    
    parser.add_argument(
        "connection",
        help="Database connection string (PostgreSQL format)"
    )
    
    parser.add_argument(
        "--format",
        choices=["table", "json", "summary"],
        default="table",
        help="Output format (default: table)"
    )
    
    parser.add_argument(
        "--output", "-o",
        help="Save results to file"
    )
    
    parser.add_argument(
        "--rapid",
        action="store_true",
        default=True,
        help="Use rapid analysis mode (default: True)"
    )
    
    parser.add_argument(
        "--no-rapid",
        action="store_true",
        help="Disable rapid mode for thorough analysis"
    )
    
    args = parser.parse_args()
    
    if args.no_rapid:
        args.rapid = False
    
    try:
        asyncio.run(analyze_schema(
            args.connection,
            args.output,
            args.format,
            args.rapid
        ))
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Analysis interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]❌ Unexpected error: {e}[/red]")
        sys.exit(1)

if __name__ == "__main__":
    main()