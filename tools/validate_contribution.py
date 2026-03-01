#!/usr/bin/env python3
"""Team contribution validation and safety checker."""

import ast
import argparse
import sys
import importlib.util
from pathlib import Path
from typing import List, Dict, Any
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.models import ValidationResult

console = Console()

class TeamValidator:
    """Automated validation preventing team members from breaking core system."""
    
    def __init__(self):
        self.safe_patterns = [
            # Safe method names
            'generate', 'create', 'build', 'format', 'validate',
            # Safe imports
            'faker', 'random', 'datetime', 'typing',
        ]
        
        self.dangerous_patterns = [
            # Core system modifications
            'DefensiveGeneratorManager', 'SchemaAnalyzer', 'FeatureFlags',
            # System operations
            'subprocess', 'os.system', 'eval', 'exec',
            # File operations that could be dangerous
            'rmtree', 'unlink', 'remove'
        ]
        
        self.required_methods = {
            'generator': ['generate'],
            'validator': ['validate'],
            'scenario': []  # YAML files
        }
    
    def validate_contribution(self, file_path: Path) -> ValidationResult:
        """Check that new features integrate safely with core system."""
        
        if not file_path.exists():
            return ValidationResult(
                valid=False,
                errors=[f"File not found: {file_path}"],
                warnings=[],
                suggestions=[]
            )
        
        # Determine contribution type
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
                suggestions=["Only Python (.py) and YAML (.yaml/.yml) files are supported"]
            )
    
    def _detect_contribution_type(self, file_path: Path) -> str:
        """Detect the type of contribution from file extension and content."""
        
        if file_path.suffix.lower() in ['.yaml', '.yml']:
            return "yaml"
        elif file_path.suffix.lower() == '.py':
            return "python"
        else:
            return "unknown"
    
    def _validate_python_contribution(self, file_path: Path) -> ValidationResult:
        """Validate Python file contribution."""
        
        errors = []
        warnings = []
        suggestions = []
        
        try:
            # Read and parse file
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Parse AST for static analysis
            try:
                tree = ast.parse(content)
            except SyntaxError as e:
                return ValidationResult(
                    valid=False,
                    errors=[f"Syntax error: {e}"],
                    warnings=[],
                    suggestions=["Fix syntax errors and try again"]
                )
            
            # Check for dangerous patterns
            dangerous_found = []
            for pattern in self.dangerous_patterns:
                if pattern in content:
                    dangerous_found.append(pattern)
            
            if dangerous_found:
                errors.append(f"Dangerous patterns found: {', '.join(dangerous_found)}")
                suggestions.append("Remove dangerous operations and use safe alternatives")
            
            # Check class structure for generators
            classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
            
            if not classes:
                warnings.append("No classes found - consider using class-based generators")
                suggestions.append("Follow template structure with classes")
            
            for class_node in classes:
                # Check for required methods
                class_name = class_node.name.lower()
                
                if 'generator' in class_name:
                    methods = [node.name for node in class_node.body if isinstance(node, ast.FunctionDef)]
                    
                    if 'generate' not in methods:
                        errors.append(f"Generator class {class_node.name} missing 'generate' method")
                    
                    if '__init__' not in methods:
                        warnings.append(f"Generator class {class_node.name} missing '__init__' method")
            
            # Check imports for safety
            imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
            
            safe_imports = True
            for import_node in imports:
                if isinstance(import_node, ast.Import):
                    for alias in import_node.names:
                        if any(dangerous in alias.name for dangerous in self.dangerous_patterns):
                            errors.append(f"Dangerous import: {alias.name}")
                            safe_imports = False
                
                elif isinstance(import_node, ast.ImportFrom):
                    module = import_node.module or ""
                    if any(dangerous in module for dangerous in self.dangerous_patterns):
                        errors.append(f"Dangerous import from: {module}")
                        safe_imports = False
            
            # Try to import and test basic functionality
            if safe_imports and not errors:
                test_result = self._test_file_execution(file_path)
                if not test_result['success']:
                    warnings.append(f"File execution test failed: {test_result['error']}")
                    suggestions.append("Fix runtime errors before submitting")
            
            # Style and best practice suggestions
            if len(content) > 10000:  # Large files
                warnings.append("Large file - consider breaking into smaller modules")
            
            if 'TODO' in content:
                suggestions.append("Complete TODOs before submitting")
            
            if not any('"""' in line or "'''" in line for line in content.split('\n')):
                suggestions.append("Add docstrings to classes and methods")
            
        except Exception as e:
            return ValidationResult(
                valid=False,
                errors=[f"Validation error: {str(e)}"],
                warnings=[],
                suggestions=["Check file format and try again"]
            )
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    def _validate_yaml_contribution(self, file_path: Path) -> ValidationResult:
        """Validate YAML scenario/config file."""
        
        errors = []
        warnings = []
        suggestions = []
        
        try:
            import yaml
            
            with open(file_path, 'r', encoding='utf-8') as f:
                try:
                    data = yaml.safe_load(f)
                except yaml.YAMLError as e:
                    return ValidationResult(
                        valid=False,
                        errors=[f"YAML parsing error: {e}"],
                        warnings=[],
                        suggestions=["Fix YAML syntax and try again"]
                    )
            
            # Check for required scenario structure
            if isinstance(data, dict):
                if 'name' not in data:
                    warnings.append("Missing 'name' field in scenario")
                
                if 'entities' not in data:
                    errors.append("Missing 'entities' section")
                else:
                    entities = data['entities']
                    if not isinstance(entities, dict):
                        errors.append("'entities' must be a dictionary")
                    else:
                        for entity, count in entities.items():
                            if not isinstance(count, int) or count < 0:
                                errors.append(f"Invalid count for {entity}: must be positive integer")
                
                # Check for reasonable values
                if 'entities' in data and isinstance(data['entities'], dict):
                    total_records = sum(data['entities'].values())
                    if total_records > 1000000:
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
                suggestions=["Check YAML file format"]
            )
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    def _test_file_execution(self, file_path: Path) -> Dict[str, Any]:
        """Test if file can be imported and basic functionality works."""
        
        try:
            # Create module spec
            spec = importlib.util.spec_from_file_location("test_module", file_path)
            if spec is None:
                return {"success": False, "error": "Could not create module spec"}
            
            # Import module
            module = importlib.util.module_from_spec(spec)
            
            # Execute module
            spec.loader.exec_module(module)
            
            # Look for generator classes and test basic functionality
            for name in dir(module):
                obj = getattr(module, name)
                if (isinstance(obj, type) and 
                    'generator' in name.lower() and 
                    hasattr(obj, 'generate')):
                    
                    # Try to create instance and generate sample data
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

def display_validation_results(file_path: Path, result: ValidationResult):
    """Display validation results in a formatted way."""
    
    # Header
    status_color = "green" if result.valid else "red"
    status_text = "✅ VALID" if result.valid else "❌ INVALID"
    
    console.print(Panel(
        f"[bold {status_color}]{status_text}[/bold {status_color}]\n"
        f"File: [cyan]{file_path}[/cyan]",
        title="Validation Results"
    ))
    
    # Results table
    if result.errors or result.warnings or result.suggestions:
        table = Table()
        table.add_column("Type", style="bold")
        table.add_column("Message")
        
        for error in result.errors:
            table.add_row("[red]❌ Error[/red]", error)
        
        for warning in result.warnings:
            table.add_row("[yellow]⚠️  Warning[/yellow]", warning)
        
        for suggestion in result.suggestions:
            table.add_row("[blue]💡 Suggestion[/blue]", suggestion)
        
        console.print(table)
    else:
        console.print("[green]🎉 Perfect! No issues found.[/green]")
    
    # Next steps
    if result.valid:
        console.print(Panel(
            "[bold green]✅ Ready to integrate![/bold green]\n"
            "Your contribution passes all safety checks.\n\n"
            "[cyan]Next steps:[/cyan]\n"
            "1. Test your changes thoroughly\n"
            "2. Add unit tests if applicable\n" 
            "3. Commit your changes\n"
            "4. Share with the team",
            title="🚀 Good to Go!"
        ))
    else:
        console.print(Panel(
            "[bold red]🛠️  Fixes needed[/bold red]\n"
            "Please address the errors above before submitting.\n\n"
            "[yellow]Tips:[/yellow]\n"
            "• Use templates as starting points\n"
            "• Check existing examples\n"
            "• Ask for help if stuck\n"
            "• Run validation again after fixes",
            title="⚠️  Action Required"
        ))

def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="V4 Team Contribution Validator - Ensure safe integration",
        epilog="""
Examples:
  python tools/validate_contribution.py generators/my_generator.py
  python tools/validate_contribution.py scenarios/my_scenario.yaml
  python tools/validate_contribution.py --check-all team/alice/
        """
    )
    
    parser.add_argument(
        "file",
        help="File or directory to validate"
    )
    
    parser.add_argument(
        "--check-all",
        action="store_true",
        help="Validate all Python/YAML files in directory"
    )
    
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors"
    )
    
    parser.add_argument(
        "--format",
        choices=["detailed", "summary", "json"],
        default="detailed",
        help="Output format"
    )
    
    args = parser.parse_args()
    
    file_path = Path(args.file)
    
    if not file_path.exists():
        console.print(f"[red]❌ File not found: {file_path}[/red]")
        sys.exit(1)
    
    validator = TeamValidator()
    
    try:
        if args.check_all and file_path.is_dir():
            # Validate all files in directory
            files_to_check = []
            for pattern in ["**/*.py", "**/*.yaml", "**/*.yml"]:
                files_to_check.extend(file_path.glob(pattern))
            
            if not files_to_check:
                console.print(f"[yellow]No Python or YAML files found in {file_path}[/yellow]")
                return
            
            console.print(f"[blue]🔍 Validating {len(files_to_check)} files...[/blue]\n")
            
            all_valid = True
            for file_to_check in files_to_check:
                result = validator.validate_contribution(file_to_check)
                
                if args.format == "summary":
                    status = "✅" if result.valid else "❌"
                    console.print(f"{status} {file_to_check}")
                else:
                    display_validation_results(file_to_check, result)
                    console.print()
                
                if not result.valid or (args.strict and result.warnings):
                    all_valid = False
            
            sys.exit(0 if all_valid else 1)
            
        else:
            # Validate single file
            result = validator.validate_contribution(file_path)
            
            if args.format == "json":
                import json
                output = {
                    "file": str(file_path),
                    "valid": result.valid,
                    "errors": result.errors,
                    "warnings": result.warnings,
                    "suggestions": result.suggestions
                }
                console.print(json.dumps(output, indent=2))
            else:
                display_validation_results(file_path, result)
            
            # Exit with error code if validation failed
            if not result.valid or (args.strict and result.warnings):
                sys.exit(1)
    
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Validation cancelled[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]❌ Validation failed: {e}[/red]")
        sys.exit(1)

if __name__ == "__main__":
    main()