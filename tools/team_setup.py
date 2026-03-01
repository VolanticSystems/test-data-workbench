#!/usr/bin/env python3
"""Team setup and onboarding tool."""

import argparse
import sys
import subprocess
from pathlib import Path
from rich.console import Console
from rich.prompt import Prompt, Confirm
from rich.panel import Panel
from rich.table import Table

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.template_generator import TeamTemplateGenerator

console = Console()

def create_team_workspace(project_dir: Path, team_member: str, skill_level: str):
    """Create personalized workspace for team member."""
    
    console.print(f"[bold green]👤 Setting up workspace for {team_member}[/bold green]")
    
    # Create personal directory
    personal_dir = project_dir / "team" / team_member
    personal_dir.mkdir(parents=True, exist_ok=True)
    
    # Create skill-level appropriate directories
    if skill_level == "beginner":
        dirs = ["scenarios", "basic_generators", "documentation"]
    elif skill_level == "intermediate":
        dirs = ["generators", "validators", "tests"]
    else:  # advanced
        dirs = ["core", "optimization", "analysis"]
    
    for dir_name in dirs:
        (personal_dir / dir_name).mkdir(exist_ok=True)
    
    # Create personalized README
    readme_content = f"""
# {team_member}'s V4 Workspace

Welcome to your personalized development area!

## Your Skill Level: {skill_level.title()}

### Safe Areas for You:
{'- Edit scenario files (*.yaml)' if skill_level == 'beginner' else ''}
{'- Create basic generators from templates' if skill_level == 'beginner' else ''}
{'- Customize generator logic' if skill_level == 'intermediate' else ''}
{'- Add validation rules' if skill_level == 'intermediate' else ''}
{'- Modify core systems' if skill_level == 'advanced' else ''}
{'- Optimize performance' if skill_level == 'advanced' else ''}

### Your Tasks:
1. Start with templates in `../templates/`
2. Copy templates to your workspace
3. Customize and test
4. Submit for validation

### Quick Commands:
```bash
# Validate your changes
python ../tools/validate_contribution.py your_file.py

# Test your generator
python your_generator.py

# Run all tests
python -m pytest tests/
```

### Need Help?
- Check `../docs/` for guides
- Look at existing examples
- Ask in team chat
- Use validation tools
"""
    
    with open(personal_dir / "README.md", "w") as f:
        f.write(readme_content)
    
    console.print(f"✅ Created workspace: {personal_dir}")
    return personal_dir

def setup_git_hooks(project_dir: Path):
    """Set up Git hooks for team safety."""
    
    hooks_dir = project_dir / ".git" / "hooks"
    if not hooks_dir.exists():
        console.print("[yellow]⚠️  No Git repository found, skipping hooks setup[/yellow]")
        return
    
    # Pre-commit hook for validation
    pre_commit_hook = hooks_dir / "pre-commit"
    hook_content = """#!/bin/bash
# V4 Team Safety Pre-commit Hook

echo "🔍 Running V4 team safety checks..."

# Check for modified Python files
modified_files=$(git diff --cached --name-only --diff-filter=ACM | grep '\.py$')

if [ -n "$modified_files" ]; then
    echo "Validating Python files:"
    for file in $modified_files; do
        echo "  📁 $file"
        python tools/validate_contribution.py "$file"
        if [ $? -ne 0 ]; then
            echo "❌ Validation failed for $file"
            echo "Please fix issues before committing"
            exit 1
        fi
    done
fi

echo "✅ All safety checks passed"
exit 0
"""
    
    with open(pre_commit_hook, "w") as f:
        f.write(hook_content)
    
    pre_commit_hook.chmod(0o755)
    console.print("✅ Git pre-commit hook installed")

def create_team_config(project_dir: Path, team_info: dict):
    """Create team configuration file."""
    
    import yaml
    
    config = {
        'team': team_info,
        'project': {
            'name': project_dir.name,
            'created': str(Path.cwd()),
            'version': '4.0.0'
        },
        'safety': {
            'validation_required': True,
            'auto_backup': True,
            'feature_flags': {
                'experimental': False,
                'advanced_features': any(m['skill'] == 'advanced' for m in team_info['members'])
            }
        },
        'workflows': {
            'contribution_flow': [
                'Copy appropriate template',
                'Make changes in personal workspace',
                'Run validation tools',
                'Test thoroughly',
                'Submit for review'
            ]
        }
    }
    
    config_file = project_dir / "team_config.yaml"
    with open(config_file, "w") as f:
        yaml.dump(config, f, default_flow_style=False)
    
    console.print(f"✅ Team config saved: {config_file}")

def setup_team_development(project_dir: Path):
    """Interactive team setup."""
    
    console.print(Panel(
        "[bold blue]👥 V4 Team Setup Wizard[/bold blue]\n"
        "Let's configure your team for safe, collaborative development!",
        title="Team Onboarding"
    ))
    
    # Collect team information
    team_members = []
    
    console.print("\n[bold yellow]📝 Team Member Registration[/bold yellow]")
    
    while True:
        name = Prompt.ask("Team member name (or 'done' to finish)")
        if name.lower() == 'done':
            break
        
        skill_level = Prompt.ask(
            "Skill level",
            choices=["beginner", "intermediate", "advanced"],
            default="beginner"
        )
        
        focus_area = Prompt.ask(
            "Preferred focus area",
            choices=["generators", "scenarios", "validation", "documentation", "any"],
            default="any"
        )
        
        team_members.append({
            'name': name,
            'skill': skill_level,
            'focus': focus_area
        })
        
        # Create workspace
        workspace = create_team_workspace(project_dir, name, skill_level)
        
        console.print(f"✅ {name} registered as {skill_level} developer\n")
    
    if not team_members:
        console.print("[red]No team members registered![/red]")
        return
    
    # Team summary
    summary_table = Table(title="👥 Team Summary")
    summary_table.add_column("Name", style="cyan")
    summary_table.add_column("Skill Level", style="magenta")
    summary_table.add_column("Focus Area", style="green")
    
    for member in team_members:
        summary_table.add_row(member['name'], member['skill'], member['focus'])
    
    console.print(summary_table)
    
    # Create team configuration
    team_info = {
        'members': team_members,
        'setup_date': str(Path.cwd()),
        'project_type': 'hackathon_adaptive'
    }
    
    create_team_config(project_dir, team_info)
    
    # Set up safety measures
    if Confirm.ask("\nSet up Git safety hooks?", default=True):
        setup_git_hooks(project_dir)
    
    # Create team documentation
    create_team_documentation(project_dir, team_members)
    
    # Final recommendations
    console.print(Panel(
        "[bold green]🎉 Team Setup Complete![/bold green]\n\n"
        "[yellow]Next steps:[/yellow]\n"
        "1. Each team member should read their personal README\n"
        "2. Review the generated templates\n"
        "3. Start with small contributions\n"
        "4. Use validation tools frequently\n\n"
        "[cyan]Commands to remember:[/cyan]\n"
        "• python tools/validate_contribution.py <file>\n"
        "• python tools/analyze_schema.py <connection>\n"
        "• python tools/rapid_deploy.py <connection>",
        title="🚀 Ready to Go!"
    ))

def create_team_documentation(project_dir: Path, team_members: list):
    """Create team-specific documentation."""
    
    docs_dir = project_dir / "docs" / "team"
    docs_dir.mkdir(parents=True, exist_ok=True)
    
    # Quick start guide
    quick_start = """
# V4 Team Quick Start Guide

## For Everyone
1. **First time?** Read your personal README in `team/your_name/`
2. **Starting a task?** Copy appropriate template from `generators/templates/`
3. **Made changes?** Run validation: `python tools/validate_contribution.py your_file.py`
4. **Before committing?** Git hooks will auto-validate (if enabled)

## By Skill Level

### Beginners 🌱
- **Safe areas:** `scenarios/`, `generators/templates/basic_*`
- **Start with:** Copying and modifying basic templates
- **Tools:** Basic template generator, scenario editor

### Intermediate 🌿  
- **Safe areas:** Custom generators, validation rules
- **Start with:** Relationship-aware templates
- **Tools:** Generator factory, validation framework

### Advanced 🌳
- **Safe areas:** Core systems, optimization, schema analysis
- **Start with:** Adaptive generator templates
- **Tools:** Full framework access

## Emergency Procedures
- **Broke something?** Git has automatic backups
- **Validation failing?** Check the error message and fix step by step
- **Stuck?** Look at working examples or ask for help
- **System not working?** All generators have automatic fallbacks
"""
    
    with open(docs_dir / "quick_start.md", "w") as f:
        f.write(quick_start)
    
    # Team-specific assignments
    assignments = f"""
# Team Assignments

## Recommended Task Distribution

### Beginner Tasks
- Edit scenario counts in `scenarios/*.yaml`
- Customize basic generator templates
- Add documentation and examples
- Test generated data quality

### Intermediate Tasks  
- Create entity-specific generators
- Add validation rules
- Handle foreign key relationships
- Write unit tests

### Advanced Tasks
- Optimize schema analysis
- Enhance generator factory
- Add performance monitoring
- Implement new entity types

## Current Team
{chr(10).join(f'- **{member["name"]}** ({member["skill"]}): Focus on {member["focus"]}' for member in team_members)}

## Collaboration Tips
1. Work in your personal workspace first
2. Use validation tools before sharing
3. Test with small datasets initially
4. Document your changes clearly
"""
    
    with open(docs_dir / "assignments.md", "w") as f:
        f.write(assignments)
    
    console.print("✅ Team documentation created")

def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="V4 Team Setup - Configure team development environment",
        epilog="""
Examples:
  python tools/team_setup.py  # Interactive setup
  python tools/team_setup.py --project myproject
  python tools/team_setup.py --member alice --skill intermediate
        """
    )
    
    parser.add_argument(
        "--project",
        default=".",
        help="Project directory (default: current directory)"
    )
    
    parser.add_argument(
        "--member",
        help="Add single team member (requires --skill)"
    )
    
    parser.add_argument(
        "--skill",
        choices=["beginner", "intermediate", "advanced"],
        help="Skill level for --member"
    )
    
    parser.add_argument(
        "--git-hooks",
        action="store_true",
        help="Set up Git safety hooks only"
    )
    
    args = parser.parse_args()
    
    project_dir = Path(args.project).resolve()
    
    if not project_dir.exists():
        console.print(f"[red]❌ Project directory not found: {project_dir}[/red]")
        sys.exit(1)
    
    try:
        if args.git_hooks:
            setup_git_hooks(project_dir)
        elif args.member:
            if not args.skill:
                console.print("[red]❌ --skill required when using --member[/red]")
                sys.exit(1)
            create_team_workspace(project_dir, args.member, args.skill)
        else:
            setup_team_development(project_dir)
            
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Team setup cancelled[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]❌ Setup failed: {e}[/red]")
        sys.exit(1)

if __name__ == "__main__":
    main()