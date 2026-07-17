"""``tdw validate`` - check that a contribution integrates safely with the core system."""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
from pathlib import Path
from typing import Any, Dict, List

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from test_data_workbench.core.models import ValidationResult

console = Console()


def add_subparser(subparsers: "argparse._SubParsersAction") -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "validate",
        help="Validate a generator or scenario contribution (Python or YAML file)",
    )
    parser.add_argument("file", help="File or directory to validate")
    parser.add_argument(
        "--check-all", action="store_true",
        help="Validate all Python/YAML files in a directory",
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="Treat warnings as errors",
    )
    parser.add_argument(
        "--format", choices=["detailed", "summary", "json"], default="detailed",
        help="Output format",
    )
    parser.set_defaults(func=_run)
    return parser


class ContributionValidator:
    """Automated validation that keeps contributions from breaking the core system."""

    def __init__(self):
        self.dangerous_patterns = [
            "DefensiveGeneratorManager", "SchemaAnalyzer", "FeatureFlags",
            "subprocess", "os.system", "eval", "exec",
            "rmtree", "unlink", "remove",
        ]

    def validate_contribution(self, file_path: Path) -> ValidationResult:
        """Check that a contribution integrates safely with the core system."""

        if not file_path.exists():
            return ValidationResult(
                valid=False,
                errors=[f"File not found: {file_path}"],
                warnings=[],
                suggestions=[],
            )

        contrib_type = self._detect_contribution_type(file_path)

        if contrib_type == "yaml":
            return self._validate_yaml_contribution(file_path)
        elif contrib_type == "python":
            return self._validate_python_contribution(file_path)
        else:
            return ValidationResult(
                valid=False,
                errors=[f"Unsupported file type: {file_path.suffix}"],
                warnings=[],
                suggestions=["Only Python (.py) and YAML (.yaml/.yml) files are supported"],
            )

    def _detect_contribution_type(self, file_path: Path) -> str:
        if file_path.suffix.lower() in [".yaml", ".yml"]:
            return "yaml"
        elif file_path.suffix.lower() == ".py":
            return "python"
        return "unknown"

    def _validate_python_contribution(self, file_path: Path) -> ValidationResult:
        errors: List[str] = []
        warnings: List[str] = []
        suggestions: List[str] = []

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            try:
                tree = ast.parse(content)
            except SyntaxError as e:
                return ValidationResult(
                    valid=False,
                    errors=[f"Syntax error: {e}"],
                    warnings=[],
                    suggestions=["Fix syntax errors and try again"],
                )

            dangerous_found = [p for p in self.dangerous_patterns if p in content]
            if dangerous_found:
                errors.append(f"Dangerous patterns found: {', '.join(dangerous_found)}")
                suggestions.append("Remove dangerous operations and use safe alternatives")

            classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
            if not classes:
                warnings.append("No classes found - consider using class-based generators")
                suggestions.append("Follow template structure with classes")

            for class_node in classes:
                class_name = class_node.name.lower()
                if "generator" in class_name:
                    methods = [n.name for n in class_node.body if isinstance(n, ast.FunctionDef)]
                    if "generate" not in methods:
                        errors.append(f"Generator class {class_node.name} missing 'generate' method")
                    if "__init__" not in methods:
                        warnings.append(f"Generator class {class_node.name} missing '__init__' method")

            imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
            safe_imports = True
            for import_node in imports:
                if isinstance(import_node, ast.Import):
                    for alias in import_node.names:
                        if any(d in alias.name for d in self.dangerous_patterns):
                            errors.append(f"Dangerous import: {alias.name}")
                            safe_imports = False
                elif isinstance(import_node, ast.ImportFrom):
                    module = import_node.module or ""
                    if any(d in module for d in self.dangerous_patterns):
                        errors.append(f"Dangerous import from: {module}")
                        safe_imports = False

            if safe_imports and not errors:
                test_result = self._test_file_execution(file_path)
                if not test_result["success"]:
                    warnings.append(f"File execution test failed: {test_result['error']}")
                    suggestions.append("Fix runtime errors before submitting")

            if len(content) > 10000:
                warnings.append("Large file - consider breaking into smaller modules")
            if "TODO" in content:
                suggestions.append("Complete TODOs before submitting")
            if not any('"""' in line or "'''" in line for line in content.split("\n")):
                suggestions.append("Add docstrings to classes and methods")

        except Exception as e:
            return ValidationResult(
                valid=False,
                errors=[f"Validation error: {str(e)}"],
                warnings=[],
                suggestions=["Check file format and try again"],
            )

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions,
        )

    def _validate_yaml_contribution(self, file_path: Path) -> ValidationResult:
        errors: List[str] = []
        warnings: List[str] = []
        suggestions: List[str] = []

        try:
            import yaml

            with open(file_path, "r", encoding="utf-8") as f:
                try:
                    data = yaml.safe_load(f)
                except yaml.YAMLError as e:
                    return ValidationResult(
                        valid=False,
                        errors=[f"YAML parsing error: {e}"],
                        warnings=[],
                        suggestions=["Fix YAML syntax and try again"],
                    )

            if isinstance(data, dict):
                if "name" not in data:
                    warnings.append("Missing 'name' field in scenario")

                if "entities" not in data:
                    errors.append("Missing 'entities' section")
                else:
                    entities = data["entities"]
                    if not isinstance(entities, dict):
                        errors.append("'entities' must be a dictionary")
                    else:
                        for entity, count in entities.items():
                            if not isinstance(count, int) or count < 0:
                                errors.append(f"Invalid count for {entity}: must be positive integer")

                if "entities" in data and isinstance(data["entities"], dict):
                    total_records = sum(data["entities"].values())
                    if total_records > 1_000_000:
                        warnings.append("Very large dataset - consider smaller counts for testing")
                    elif total_records == 0:
                        warnings.append("No records configured - add entity counts")
            else:
                errors.append("YAML file must contain a dictionary/object at root level")

        except Exception as e:
            return ValidationResult(
                valid=False,
                errors=[f"YAML validation error: {str(e)}"],
                warnings=[],
                suggestions=["Check YAML file format"],
            )

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions,
        )

    def _test_file_execution(self, file_path: Path) -> Dict[str, Any]:
        try:
            spec = importlib.util.spec_from_file_location("test_module", file_path)
            if spec is None:
                return {"success": False, "error": "Could not create module spec"}

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            for name in dir(module):
                obj = getattr(module, name)
                if isinstance(obj, type) and "generator" in name.lower() and hasattr(obj, "generate"):
                    try:
                        instance = obj()
                        sample = instance.generate(1)
                        if not isinstance(sample, list):
                            return {"success": False, "error": f"{name}.generate() must return a list"}
                        if len(sample) != 1:
                            return {"success": False, "error": f"{name}.generate(1) must return exactly 1 item"}
                    except Exception as e:
                        return {"success": False, "error": f"Error testing {name}: {str(e)}"}

            return {"success": True}

        except Exception as e:
            return {"success": False, "error": str(e)}


def display_validation_results(file_path: Path, result: ValidationResult) -> None:
    """Display validation results in a formatted way."""

    status_color = "green" if result.valid else "red"
    status_text = "VALID" if result.valid else "INVALID"

    console.print(Panel(
        f"[bold {status_color}]{status_text}[/bold {status_color}]\n"
        f"File: [cyan]{file_path}[/cyan]",
        title="Validation Results",
    ))

    if result.errors or result.warnings or result.suggestions:
        table = Table()
        table.add_column("Type", style="bold")
        table.add_column("Message")

        for error in result.errors:
            table.add_row("[red]Error[/red]", error)
        for warning in result.warnings:
            table.add_row("[yellow]Warning[/yellow]", warning)
        for suggestion in result.suggestions:
            table.add_row("[blue]Suggestion[/blue]", suggestion)

        console.print(table)
    else:
        console.print("[green]No issues found.[/green]")

    if result.valid:
        console.print(Panel(
            "[bold green]Ready to integrate[/bold green]\n"
            "This contribution passes all safety checks.\n\n"
            "Next steps:\n"
            "1. Test your changes thoroughly\n"
            "2. Add unit tests if applicable\n"
            "3. Commit your changes",
            title="Good to go",
        ))
    else:
        console.print(Panel(
            "[bold red]Fixes needed[/bold red]\n"
            "Please address the errors above before submitting.\n\n"
            "Tips:\n"
            "- Use templates as starting points\n"
            "- Check existing examples\n"
            "- Run validation again after fixes",
            title="Action required",
        ))


def _run(args: argparse.Namespace) -> int:
    file_path = Path(args.file)

    if not file_path.exists():
        console.print(f"[red]File not found: {file_path}[/red]")
        return 1

    validator = ContributionValidator()

    if args.check_all and file_path.is_dir():
        files_to_check: List[Path] = []
        for pattern in ["**/*.py", "**/*.yaml", "**/*.yml"]:
            files_to_check.extend(file_path.glob(pattern))

        if not files_to_check:
            console.print(f"[yellow]No Python or YAML files found in {file_path}[/yellow]")
            return 0

        console.print(f"[blue]Validating {len(files_to_check)} files...[/blue]\n")

        all_valid = True
        for file_to_check in files_to_check:
            result = validator.validate_contribution(file_to_check)

            if args.format == "summary":
                status = "OK" if result.valid else "FAIL"
                console.print(f"{status}  {file_to_check}")
            else:
                display_validation_results(file_to_check, result)
                console.print()

            if not result.valid or (args.strict and result.warnings):
                all_valid = False

        return 0 if all_valid else 1

    result = validator.validate_contribution(file_path)

    if args.format == "json":
        output = {
            "file": str(file_path),
            "valid": result.valid,
            "errors": result.errors,
            "warnings": result.warnings,
            "suggestions": result.suggestions,
        }
        console.print(json.dumps(output, indent=2))
    else:
        display_validation_results(file_path, result)

    if not result.valid or (args.strict and result.warnings):
        return 1
    return 0
