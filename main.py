#!/usr/bin/env python3
"""V4 Adaptive Framework - Main Entry Point

The ultimate test data generation system for unknown production databases.
Built for hackathon teams with 90-second deployment challenge.
"""

import asyncio
import argparse
import sys
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# Add current directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

console = Console()

def show_welcome():
    """Display welcome message and system overview."""
    
    console.print(Panel(
        "[bold blue]🚀 V4 ADAPTIVE FRAMEWORK[/bold blue]\n"
        "[cyan]Team-Resilient Schema Analysis System[/cyan]\n\n"
        "[yellow]⚡ 90-Second Challenge:[/yellow] Analyze unknown databases\n"
        "[green]🛡️  Defensive Design:[/green] Automatic fallbacks prevent failure\n" 
        "[magenta]👥 Team-First:[/magenta] Safe contribution paths for all skill levels",
        title="Welcome to V4",
        border_style="blue"
    ))

def show_quick_commands():
    """Show most common usage patterns."""
    
    table = Table(title="🎯 Quick Commands")
    table.add_column("Command", style="cyan")
    table.add_column("Description", style="green")
    table.add_column("Example", style="yellow")
    
    table.add_row(
        "🚀 Rapid Deploy",
        "90-second challenge",
        "python main.py rapid postgres://user:pass@host/db"
    )
    table.add_row(
        "🔍 Analyze Schema", 
        "Discover database structure",
        "python main.py analyze postgres://user:pass@host/db"
    )
    table.add_row(
        "👥 Team Setup",
        "Configure team workspace",
        "python main.py team-setup"
    )
    table.add_row(
        "🌐 Start API",
        "Launch coordination server",
        "python main.py api"
    )
    table.add_row(
        "🧪 Run Tests",
        "Validate system health",
        "python main.py test"
    )
    table.add_row(
        "📊 Demo Check",
        "Presentation readiness",
        "python main.py demo-status"
    )
    
    console.print(table)

def show_skill_paths():
    """Show contribution paths by skill level."""
    
    console.print("\n[bold yellow]🎯 Choose Your Adventure[/bold yellow]\n")
    
    # Beginner path
    console.print("[green]🌱 Beginner Path:[/green]")
    console.print("  • Edit scenario files: [cyan]scenarios/*.yaml[/cyan]")
    console.print("  • Use basic templates: [cyan]generators/templates/basic_*[/cyan]")
    console.print("  • Start with: [cyan]python main.py team-setup --member YOUR_NAME --skill beginner[/cyan]")
    
    # Intermediate path  
    console.print("\n[blue]🌿 Intermediate Path:[/blue]")
    console.print("  • Create custom generators with relationships")
    console.print("  • Add validation rules and business logic")
    console.print("  • Start with: [cyan]python main.py team-setup --member YOUR_NAME --skill intermediate[/cyan]")
    
    # Advanced path
    console.print("\n[red]🌳 Advanced Path:[/red]")
    console.print("  • Optimize core systems and algorithms")
    console.print("  • Add new entity type detection")
    console.print("  • Start with: [cyan]python main.py team-setup --member YOUR_NAME --skill advanced[/cyan]")

async def cmd_rapid_deploy(connection_string: str, output_dir: str = "generated"):
    """Execute rapid deployment challenge."""
    from tools.rapid_deploy import rapid_deploy
    
    console.print("[bold red]🚀 INITIATING 90-SECOND CHALLENGE[/bold red]")
    success = await rapid_deploy(connection_string, output_dir)
    return success

async def cmd_analyze_schema(connection_string: str, output_file: str = None):
    """Analyze database schema."""
    from tools.analyze_schema import analyze_schema
    
    console.print("[bold blue]🔍 ANALYZING DATABASE SCHEMA[/bold blue]")
    await analyze_schema(connection_string, output_file)

def cmd_team_setup(member_name: str = None, skill_level: str = None):
    """Set up team development environment."""
    from tools.team_setup import main as team_setup_main
    import sys
    
    console.print("[bold green]👥 SETTING UP TEAM ENVIRONMENT[/bold green]")
    
    # Prepare arguments for team_setup
    old_argv = sys.argv
    sys.argv = ["team_setup.py"]
    
    if member_name and skill_level:
        sys.argv.extend(["--member", member_name, "--skill", skill_level])
    
    try:
        team_setup_main()
    finally:
        sys.argv = old_argv

def cmd_start_api(host: str = "127.0.0.1", port: int = 8000):
    """Start team coordination API."""
    import uvicorn
    from api.main import app
    
    console.print(f"[bold magenta]🌐 STARTING API SERVER[/bold magenta]")
    console.print(f"📡 Server: http://{host}:{port}")
    console.print(f"📚 Docs: http://{host}:{port}/docs")
    
    uvicorn.run(app, host=host, port=port)

def cmd_run_tests():
    """Run integration tests."""
    import subprocess
    
    console.print("[bold cyan]🧪 RUNNING SYSTEM TESTS[/bold cyan]")
    
    result = subprocess.run([
        sys.executable, "tests/test_integration.py"
    ], cwd=Path(__file__).parent)
    
    return result.returncode == 0

def cmd_demo_status():
    """Check demo readiness."""
    from core.demo_coordinator import DemoCoordinator
    
    console.print("[bold yellow]📊 CHECKING DEMO READINESS[/bold yellow]")
    
    coordinator = DemoCoordinator()
    status = coordinator.validate_demo_readiness()
    report = coordinator.get_demo_report()
    
    # Display results
    console.print(f"\n[bold]Overall Readiness:[/bold] {status.confidence_score:.1%}")
    
    if status.fallback_plan:
        console.print(f"[bold]Recommended Scenario:[/bold] {status.fallback_plan.name}")
        console.print(f"[dim]{status.fallback_plan.description}[/dim]")
    
    # Feature status
    console.print("\n[bold]Feature Status:[/bold]")
    for feature_name, feature_info in report["feature_status"].items():
        status_emoji = {
            "ready": "✅",
            "partial": "⚠️", 
            "broken": "❌",
            "untested": "❓"
        }.get(feature_info["status"], "❓")
        
        console.print(f"  {status_emoji} {feature_name}: {feature_info['status']}")
    
    # Recommendations
    console.print("\n[bold]Recommendations:[/bold]")
    for rec in report["recommendations"]:
        console.print(f"  • {rec}")

def cmd_validate_file(file_path: str):
    """Validate team contribution."""
    from tools.validate_contribution import main as validate_main
    import sys
    
    console.print(f"[bold blue]🔍 VALIDATING {file_path}[/bold blue]")
    
    old_argv = sys.argv
    sys.argv = ["validate_contribution.py", file_path]
    
    try:
        validate_main()
    finally:
        sys.argv = old_argv

def cmd_benchmark():
    """Run performance benchmark."""
    from tools.rapid_deploy import benchmark_mode
    
    console.print("[bold red]🏁 RUNNING PERFORMANCE BENCHMARK[/bold red]")
    benchmark_mode()

async def main():
    """Main CLI interface."""
    
    parser = argparse.ArgumentParser(
        description="V4 Adaptive Framework - Team-Resilient Schema Analysis System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py rapid "postgresql://user:pass@host:5432/db"
  python main.py analyze "postgresql://user:pass@host:5432/db" 
  python main.py team-setup --member alice --skill intermediate
  python main.py api --port 8080
  python main.py test
  python main.py demo-status
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Rapid deployment command
    rapid_parser = subparsers.add_parser('rapid', help='90-second deployment challenge')
    rapid_parser.add_argument('connection', help='Database connection string')
    rapid_parser.add_argument('--output', '-o', default='generated', help='Output directory')
    
    # Schema analysis command
    analyze_parser = subparsers.add_parser('analyze', help='Analyze database schema')
    analyze_parser.add_argument('connection', help='Database connection string')
    analyze_parser.add_argument('--output', '-o', help='Output file')
    
    # Team setup command
    team_parser = subparsers.add_parser('team-setup', help='Configure team environment')
    team_parser.add_argument('--member', help='Team member name')
    team_parser.add_argument('--skill', choices=['beginner', 'intermediate', 'advanced'], help='Skill level')
    
    # API server command
    api_parser = subparsers.add_parser('api', help='Start coordination API server')
    api_parser.add_argument('--host', default='127.0.0.1', help='Host address')
    api_parser.add_argument('--port', type=int, default=8000, help='Port number')
    
    # Test command
    subparsers.add_parser('test', help='Run integration tests')
    
    # Demo status command
    subparsers.add_parser('demo-status', help='Check presentation readiness')
    
    # Validate command
    validate_parser = subparsers.add_parser('validate', help='Validate contribution')
    validate_parser.add_argument('file', help='File to validate')
    
    # Benchmark command
    subparsers.add_parser('benchmark', help='Run performance benchmark')
    
    # Interactive mode (no command)
    args = parser.parse_args()
    
    if not args.command:
        # Interactive mode
        show_welcome()
        show_quick_commands()
        show_skill_paths()
        
        console.print(Panel(
            "[bold green]🎯 Ready to Get Started?[/bold green]\n\n"
            "[cyan]For hackathon teams:[/cyan]\n"
            "1. Run rapid deployment: [yellow]python main.py rapid <connection>[/yellow]\n"
            "2. Set up team: [yellow]python main.py team-setup[/yellow]\n"
            "3. Check demo readiness: [yellow]python main.py demo-status[/yellow]\n\n"
            "[cyan]For development:[/cyan]\n"
            "1. Analyze schema: [yellow]python main.py analyze <connection>[/yellow]\n"
            "2. Start API: [yellow]python main.py api[/yellow]\n"
            "3. Run tests: [yellow]python main.py test[/yellow]",
            title="🚀 Next Steps"
        ))
        return
    
    # Execute commands
    try:
        if args.command == 'rapid':
            success = await cmd_rapid_deploy(args.connection, args.output)
            sys.exit(0 if success else 1)
            
        elif args.command == 'analyze':
            await cmd_analyze_schema(args.connection, args.output)
            
        elif args.command == 'team-setup':
            cmd_team_setup(args.member, args.skill)
            
        elif args.command == 'api':
            cmd_start_api(args.host, args.port)
            
        elif args.command == 'test':
            success = cmd_run_tests()
            sys.exit(0 if success else 1)
            
        elif args.command == 'demo-status':
            cmd_demo_status()
            
        elif args.command == 'validate':
            cmd_validate_file(args.file)
            
        elif args.command == 'benchmark':
            cmd_benchmark()
            
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Operation cancelled by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]❌ Error: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())