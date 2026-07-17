"""``tdw team`` - configure a team development workspace."""

from __future__ import annotations

import argparse
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from test_data_workbench import __version__

console = Console()


def add_subparser(subparsers: "argparse._SubParsersAction") -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "team",
        help="Configure a team development workspace (personal directories, safety hooks, templates)",
    )
    parser.add_argument(
        "--project", default=".",
        help="Project directory (default: current directory)",
    )
    parser.add_argument(
        "--member",
        help="Add a single team member (requires --skill)",
    )
    parser.add_argument(
        "--skill", choices=["beginner", "intermediate", "advanced"],
        help="Skill level for --member",
    )
    parser.add_argument(
        "--git-hooks", action="store_true",
        help="Set up Git safety hooks only",
    )
    parser.set_defaults(func=_run)
    return parser


def _run(args: argparse.Namespace) -> int:
    project_dir = Path(args.project).resolve()

    if not project_dir.exists():
        console.print(f"[red]Project directory not found: {project_dir}[/red]")
        return 1

    if args.git_hooks:
        setup_git_hooks(project_dir)
    elif args.member:
        if not args.skill:
            console.print("[red]--skill is required when using --member[/red]")
            return 1
        create_team_workspace(project_dir, args.member, args.skill)
    else:
        setup_team_development(project_dir)

    return 0


def create_team_workspace(project_dir: Path, team_member: str, skill_level: str) -> Path:
    """Create a personalized workspace for a team member."""

    console.print(f"[bold green]Setting up workspace for {team_member}[/bold green]")

    personal_dir = project_dir / "team" / team_member
    personal_dir.mkdir(parents=True, exist_ok=True)

    if skill_level == "beginner":
        dirs = ["scenarios", "basic_generators", "documentation"]
    elif skill_level == "intermediate":
        dirs = ["generators", "validators", "tests"]
    else:  # advanced
        dirs = ["core", "optimization", "analysis"]

    for dir_name in dirs:
        (personal_dir / dir_name).mkdir(exist_ok=True)

    readme_content = f"""
# {team_member}'s Test Data Workbench Workspace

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
tdw validate your_file.py

# Test your generator
python your_generator.py

# Run all tests
python -m pytest tests/
```

### Need Help?
- Check `../docs/` for guides
- Look at existing examples
- Use validation tools
"""

    with open(personal_dir / "README.md", "w") as f:
        f.write(readme_content)

    console.print(f"Created workspace: {personal_dir}")
    return personal_dir


def setup_git_hooks(project_dir: Path) -> None:
    """Set up Git hooks for team safety."""

    hooks_dir = project_dir / ".git" / "hooks"
    if not hooks_dir.exists():
        console.print("[yellow]No Git repository found, skipping hooks setup[/yellow]")
        return

    pre_commit_hook = hooks_dir / "pre-commit"
    hook_content = """#!/bin/bash
# Test Data Workbench pre-commit safety hook

echo "Running contribution safety checks..."

modified_files=$(git diff --cached --name-only --diff-filter=ACM | grep '\\.py$')

if [ -n "$modified_files" ]; then
    echo "Validating Python files:"
    for file in $modified_files; do
        echo "  $file"
        tdw validate "$file"
        if [ $? -ne 0 ]; then
            echo "Validation failed for $file"
            echo "Please fix issues before committing"
            exit 1
        fi
    done
fi

echo "All safety checks passed"
exit 0
"""

    with open(pre_commit_hook, "w") as f:
        f.write(hook_content)

    pre_commit_hook.chmod(0o755)
    console.print("Git pre-commit hook installed")


def create_team_config(project_dir: Path, team_info: dict) -> None:
    """Create the team configuration file."""

    import yaml

    config = {
        "team": team_info,
        "project": {
            "name": project_dir.name,
            "version": __version__,
        },
        "safety": {
            "validation_required": True,
            "auto_backup": True,
            "feature_flags": {
                "experimental": False,
                "advanced_features": any(m["skill"] == "advanced" for m in team_info["members"]),
            },
        },
        "workflows": {
            "contribution_flow": [
                "Copy appropriate template",
                "Make changes in personal workspace",
                "Run validation tools",
                "Test thoroughly",
                "Submit for review",
            ],
        },
    }

    config_file = project_dir / "team_config.yaml"
    with open(config_file, "w") as f:
        yaml.dump(config, f, default_flow_style=False)

    console.print(f"Team config saved: {config_file}")


def setup_team_development(project_dir: Path) -> None:
    """Interactive team setup."""

    console.print(Panel(
        "[bold blue]Team Setup[/bold blue]\n"
        "Let's configure your team for safe, collaborative development.",
        title="Team Onboarding",
    ))

    team_members = []

    console.print("\n[bold yellow]Team member registration[/bold yellow]")

    while True:
        name = Prompt.ask("Team member name (or 'done' to finish)")
        if name.lower() == "done":
            break

        skill_level = Prompt.ask(
            "Skill level",
            choices=["beginner", "intermediate", "advanced"],
            default="beginner",
        )

        focus_area = Prompt.ask(
            "Preferred focus area",
            choices=["generators", "scenarios", "validation", "documentation", "any"],
            default="any",
        )

        team_members.append({"name": name, "skill": skill_level, "focus": focus_area})

        create_team_workspace(project_dir, name, skill_level)

        console.print(f"{name} registered as {skill_level} developer\n")

    if not team_members:
        console.print("[red]No team members registered[/red]")
        return

    summary_table = Table(title="Team Summary")
    summary_table.add_column("Name", style="cyan")
    summary_table.add_column("Skill Level", style="magenta")
    summary_table.add_column("Focus Area", style="green")

    for member in team_members:
        summary_table.add_row(member["name"], member["skill"], member["focus"])

    console.print(summary_table)

    team_info = {"members": team_members}
    create_team_config(project_dir, team_info)

    if Confirm.ask("\nSet up Git safety hooks?", default=True):
        setup_git_hooks(project_dir)

    create_team_documentation(project_dir, team_members)

    console.print(Panel(
        "[bold green]Team setup complete[/bold green]\n\n"
        "Next steps:\n"
        "1. Each team member should read their personal README\n"
        "2. Review the generated templates\n"
        "3. Start with small contributions\n"
        "4. Use validation tools frequently\n\n"
        "Commands to remember:\n"
        "- tdw validate <file>\n"
        "- tdw analyze <connection>\n"
        "- tdw deploy <connection>",
        title="Ready to go",
    ))


def create_team_documentation(project_dir: Path, team_members: list) -> None:
    """Create team-specific documentation."""

    docs_dir = project_dir / "docs" / "team"
    docs_dir.mkdir(parents=True, exist_ok=True)

    quick_start = """
# Team Quick Start Guide

## For Everyone
1. **First time?** Read your personal README in `team/your_name/`
2. **Starting a task?** Copy the appropriate template from `generators/templates/`
3. **Made changes?** Run validation: `tdw validate your_file.py`
4. **Before committing?** Git hooks will auto-validate (if enabled)

## By Skill Level

### Beginners
- **Safe areas:** `scenarios/`, `generators/templates/basic_*`
- **Start with:** Copying and modifying basic templates
- **Tools:** Basic template generator, scenario editor

### Intermediate
- **Safe areas:** Custom generators, validation rules
- **Start with:** Relationship-aware templates
- **Tools:** Generator factory, validation framework

### Advanced
- **Safe areas:** Core systems, optimization, schema analysis
- **Start with:** Adaptive generator templates
- **Tools:** Full framework access

## Troubleshooting
- **Broke something?** Git has automatic backups
- **Validation failing?** Check the error message and fix step by step
- **Stuck?** Look at working examples or ask for help
- **System not working?** All generators have automatic fallbacks
"""

    with open(docs_dir / "quick_start.md", "w") as f:
        f.write(quick_start)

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
- Enhance the generator factory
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

    console.print("Team documentation created")
