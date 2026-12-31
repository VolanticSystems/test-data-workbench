"""Structural checks for generators and scenarios."""

import ast
import threading
from typing import List, Dict, Any, Optional
from pathlib import Path
from dataclasses import dataclass

import yaml

from test_data_workbench.core.models import ValidationResult, SchemaInfo


MAX_LINE_LENGTH = 20_000
_PARSE_STACK_BYTES = 64 * 1024 * 1024
_stack_size_lock = threading.Lock()


def parse_untrusted(code: str) -> ast.AST:
    """Parse source that may be written to exhaust the parser.

    Deeply nested source makes the parser recurse. On a thread with a small
    stack that can overflow the stack and end the process before Python's own
    limits apply, so the parsing is done on a thread with a large one.
    """
    if any(len(line) > MAX_LINE_LENGTH for line in code.splitlines()):
        raise ValueError(f"a line is longer than {MAX_LINE_LENGTH} characters")

    outcome: Dict[str, Any] = {}

    def parse() -> None:
        try:
            outcome["tree"] = ast.parse(code)
        except BaseException as error:  # Reported to the caller below.
            outcome["error"] = error

    # The stack size applies to threads created after it is set, process-wide.
    with _stack_size_lock:
        previous = threading.stack_size(_PARSE_STACK_BYTES)
        try:
            thread = threading.Thread(target=parse, name="parse-untrusted")
            thread.start()
        finally:
            threading.stack_size(previous)
    thread.join()
    if "error" in outcome:
        raise outcome["error"]
    return outcome["tree"]


class _PlainLoader(yaml.SafeLoader):
    """Safe loading without aliases, which let a few lines expand into gigabytes."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.events.AliasEvent):
            raise yaml.YAMLError("aliases (*name) are not supported in scenarios")
        return super().compose_node(parent, index)


def _load_plain_yaml(text: str) -> Any:
    return yaml.load(text, Loader=_PlainLoader)


def is_scenario_file(path: Path) -> bool:
    """True for a YAML file that has an entities section, or that cannot be read as YAML."""
    try:
        data = _load_plain_yaml(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, ValueError, RecursionError, OSError):
        return True
    return isinstance(data, dict) and "entities" in data


def _run_problem(path: Path) -> Optional[str]:
    """Run a generator file and say what is wrong with its output, if anything."""
    namespace: Dict[str, Any] = {"__name__": "validated", "__file__": str(path)}
    try:
        exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)
        for name, value in list(namespace.items()):
            if isinstance(value, type) and name.endswith("Generator") and hasattr(value, "generate"):
                rows = value().generate(1)
                if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
                    return f"{name}.generate(1) must return a list with one dictionary"
    except Exception as error:
        return f"Running it failed: {type(error).__name__}: {error}"
    return None


@dataclass
class QualityGate:
    """Configuration for a quality gate check."""
    name: str
    description: str
    severity: str  # "error", "warning", "info"
    enabled: bool = True


class SchemaValidator:
    """Validate generated data matches schema constraints."""
    
    def __init__(self, schema_info: SchemaInfo):
        self.schema_info = schema_info
        self.table_map = {table.name: table for table in schema_info.tables}
    
    def validate_generated_data(self, entity_name: str, records: List[Dict[str, Any]]) -> ValidationResult:
        """Validate that generated data matches schema constraints."""
        
        if entity_name not in self.table_map:
            return ValidationResult(
                valid=False,
                errors=[f"Unknown entity: {entity_name}"],
                warnings=[],
                suggestions=["Check entity name against discovered schema"]
            )
        
        table = self.table_map[entity_name]
        errors = []
        warnings = []
        suggestions = []
        
        for i, record in enumerate(records):
            record_errors = self._validate_record_against_schema(record, table, i)
            errors.extend(record_errors)
        
        # Check for missing required columns
        if records:
            first_record = records[0]
            required_columns = [col.name for col in table.columns if not col.nullable]
            
            for col_name in required_columns:
                if col_name not in first_record:
                    errors.append(f"Missing required column: {col_name}")
        
        # Business rule validation
        business_rule_warnings = self._validate_business_rules(records, table)
        warnings.extend(business_rule_warnings)
        
        if not errors and not warnings:
            suggestions.append("Data quality looks excellent!")
        elif warnings and not errors:
            suggestions.append("Consider addressing warnings for better data quality")
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    def _validate_record_against_schema(self, record: Dict[str, Any], table, record_index: int) -> List[str]:
        """Validate single record against table schema."""
        
        errors = []
        
        for column in table.columns:
            col_name = column.name
            col_value = record.get(col_name)
            
            # Check null constraints
            if not column.nullable and col_value is None:
                errors.append(f"Record {record_index}: {col_name} cannot be null")
            
            # Check data type compatibility
            if col_value is not None:
                type_error = self._check_data_type(col_value, column.data_type, col_name, record_index)
                if type_error:
                    errors.append(type_error)
        
        return errors
    
    def _check_data_type(self, value: Any, expected_type: str, col_name: str, record_index: int) -> Optional[str]:
        """Check if value matches expected database type."""
        
        expected_type_lower = expected_type.lower()
        
        # Integer types
        if 'int' in expected_type_lower:
            if not isinstance(value, int):
                return f"Record {record_index}: {col_name} should be integer, got {type(value).__name__}"
        
        # String types  
        elif any(t in expected_type_lower for t in ['char', 'text', 'varchar']):
            if not isinstance(value, str):
                return f"Record {record_index}: {col_name} should be string, got {type(value).__name__}"
        
        # Numeric types
        elif any(t in expected_type_lower for t in ['decimal', 'numeric', 'float']):
            if not isinstance(value, (int, float)):
                return f"Record {record_index}: {col_name} should be numeric, got {type(value).__name__}"
        
        # Boolean types
        elif 'bool' in expected_type_lower:
            if not isinstance(value, bool):
                return f"Record {record_index}: {col_name} should be boolean, got {type(value).__name__}"
        
        return None
    
    def _validate_business_rules(self, records: List[Dict[str, Any]], table) -> List[str]:
        """Validate against detected business rules."""
        
        warnings = []
        
        for rule in self.schema_info.business_rules:
            if any(col in [c.name for c in table.columns] for col in rule.affected_columns):
                rule_warnings = self._check_business_rule(records, rule)
                warnings.extend(rule_warnings)
        
        return warnings
    
    def _check_business_rule(self, records: List[Dict[str, Any]], rule) -> List[str]:
        """Check specific business rule against records."""
        
        warnings = []
        
        if rule.rule_type == "format":
            # Check format rules (e.g., email format)
            for col_name in rule.affected_columns:
                if "email" in rule.description.lower():
                    invalid_emails = [
                        i for i, record in enumerate(records)
                        if col_name in record and record[col_name] and "@" not in str(record[col_name])
                    ]
                    if invalid_emails:
                        warnings.append(f"Invalid email format in {len(invalid_emails)} records for {col_name}")
        
        elif rule.rule_type == "range":
            # Check range rules
            for col_name in rule.affected_columns:
                if col_name in records[0] if records else {}:
                    values = [record.get(col_name) for record in records if record.get(col_name) is not None]
                    if values and all(isinstance(v, (int, float)) for v in values):
                        if any(v < 0 for v in values):
                            warnings.append(f"Negative values found in {col_name} (may violate business rules)")
        
        return warnings


class GeneratorValidator:
    """Validate generator code quality and safety."""
    
    def __init__(self):
        self.quality_gates = [
            QualityGate("syntax_check", "Valid Python syntax", "error"),
            QualityGate("required_methods", "Required methods present", "error"),
            QualityGate("safe_imports", "No dangerous imports", "error"),
            QualityGate("docstrings", "Has class/method documentation", "warning"),
            QualityGate("error_handling", "Has error handling", "info"),
            QualityGate("performance", "Reasonable performance", "info")
        ]
    
    def validate_generator_code(self, code: str, generator_name: str) -> ValidationResult:
        """Validate generator Python code."""
        
        errors = []
        warnings = []
        suggestions = []
        
        # Parse AST. Deeply nested or malformed input raises more than SyntaxError.
        try:
            tree = parse_untrusted(code)
        except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
            return ValidationResult(
                valid=False,
                errors=[f"Syntax error in {generator_name}: {e}"],
                warnings=[],
                suggestions=["Fix syntax errors and try again"]
            )
        
        # Run quality gate checks
        for gate in self.quality_gates:
            if not gate.enabled:
                continue
            
            gate_result = self._run_quality_gate(tree, code, gate, generator_name)
            
            if gate.severity == "error" and gate_result:
                errors.extend(gate_result)
            elif gate.severity == "warning" and gate_result:
                warnings.extend(gate_result)
            elif gate.severity == "info" and gate_result:
                suggestions.extend(gate_result)
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    def _run_quality_gate(self, tree: ast.AST, code: str, gate: QualityGate, generator_name: str) -> List[str]:
        """Run a specific quality gate check."""
        
        if gate.name == "required_methods":
            return self._check_required_methods(tree, generator_name)
        elif gate.name == "safe_imports":
            return self._check_safe_imports(tree)
        elif gate.name == "docstrings":
            return self._check_docstrings(tree)
        elif gate.name == "error_handling":
            return self._check_error_handling(tree)
        elif gate.name == "performance":
            return self._check_performance_issues(code)
        
        return []
    
    def _check_required_methods(self, tree: ast.AST, generator_name: str) -> List[str]:
        """Check that generator classes have required methods."""
        
        errors = []
        
        classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
        generator_classes = [cls for cls in classes if 'generator' in cls.name.lower()]
        
        if not generator_classes:
            errors.append(f"{generator_name}: No generator classes found")
            return errors
        
        for cls in generator_classes:
            methods = [node.name for node in cls.body if isinstance(node, ast.FunctionDef)]
            
            if 'generate' not in methods:
                errors.append(f"Class {cls.name}: Missing required 'generate' method")
            
            if '__init__' not in methods:
                errors.append(f"Class {cls.name}: Missing '__init__' method")
        
        return errors
    
    def _check_safe_imports(self, tree: ast.AST) -> List[str]:
        """Check for dangerous imports."""
        
        errors = []
        blocked_modules = {'subprocess', 'os', 'sys', 'shutil', 'socket', 'ctypes', 'importlib', 'builtins'}
        blocked_calls = {'eval', 'exec', 'compile', '__import__', 'open'}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split('.')[0] in blocked_modules:
                        errors.append(f"Dangerous import: {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if (node.module or "").split('.')[0] in blocked_modules:
                    errors.append(f"Dangerous import from: {node.module}")
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in blocked_calls:
                errors.append(f"Dangerous call: {node.func.id}() on line {node.lineno}")

        return errors

    def _check_docstrings(self, tree: ast.AST) -> List[str]:
        """Check for docstrings in classes and methods."""
        
        warnings = []
        
        classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
        functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
        
        for cls in classes:
            if not ast.get_docstring(cls):
                warnings.append(f"Class {cls.name} missing docstring")
        
        for func in functions:
            if not func.name.startswith('_') and not ast.get_docstring(func):
                warnings.append(f"Function {func.name} missing docstring")
        
        return warnings
    
    def _check_error_handling(self, tree: ast.AST) -> List[str]:
        """Check for basic error handling."""
        
        warnings = []
        
        try_blocks = [node for node in ast.walk(tree) if isinstance(node, ast.Try)]
        functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
        
        if not try_blocks and len(functions) > 2:
            warnings.append("Consider adding error handling with try/except blocks")
        
        return warnings
    
    def _check_performance_issues(self, code: str) -> List[str]:
        """Check for obvious performance issues."""
        
        suggestions = []
        
        # Check for nested loops (basic heuristic)
        if code.count('for ') > 2:
            suggestions.append("Multiple loops detected - consider performance optimization")
        
        # Check for repeated database connections
        if code.count('connect') > 1:
            suggestions.append("Multiple connections detected - consider connection pooling")
        
        return suggestions


class ContributionValidator:
    """Checks a generator or scenario file."""
    
    def __init__(self, schema_info: Optional[SchemaInfo] = None):
        self.schema_validator = SchemaValidator(schema_info) if schema_info else None
        self.generator_validator = GeneratorValidator()
    
    def validate_full_contribution(self, file_path: Path, test_data: Optional[List[Dict[str, Any]]] = None,
                                   run: bool = False) -> ValidationResult:
        """Check a file. Generator code runs only when run is True."""
        
        if file_path.suffix.lower() == '.py':
            result = self._validate_python_contribution(file_path, test_data)
            if run and result.valid:
                problem = _run_problem(file_path)
                if problem:
                    result.valid = False
                    result.errors.append(problem)
            return result
        elif file_path.suffix.lower() in ['.yaml', '.yml']:
            return self._validate_yaml_contribution(file_path)
        else:
            return ValidationResult(
                valid=False,
                errors=[f"Unsupported file type: {file_path.suffix}"],
                warnings=[],
                suggestions=[]
            )
    
    def _validate_python_contribution(self, file_path: Path, test_data: Optional[List[Dict[str, Any]]]) -> ValidationResult:
        """Validate Python generator contribution."""
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                code = f.read()
        except Exception as e:
            return ValidationResult(
                valid=False,
                errors=[f"Could not read file: {e}"],
                warnings=[],
                suggestions=[]
            )
        
        # Validate code quality
        code_result = self.generator_validator.validate_generator_code(code, file_path.stem)
        
        # If we have test data and schema, validate data quality
        if test_data and self.schema_validator:
            entity_name = file_path.stem.replace('_generator', '').replace('generator', '')
            data_result = self.schema_validator.validate_generated_data(entity_name, test_data)
            
            # Combine results
            return ValidationResult(
                valid=code_result.valid and data_result.valid,
                errors=code_result.errors + data_result.errors,
                warnings=code_result.warnings + data_result.warnings,
                suggestions=code_result.suggestions + data_result.suggestions
            )
        
        return code_result
    
    def _validate_yaml_contribution(self, file_path: Path) -> ValidationResult:
        """Validate YAML scenario contribution."""
        
        try:
            text = file_path.read_text(encoding='utf-8')
        except Exception as e:
            return ValidationResult(
                valid=False,
                errors=[f"Could not read file: {e}"],
                warnings=[],
                suggestions=[]
            )
        return self.validate_scenario_text(text)

    def validate_scenario_text(self, text: str) -> ValidationResult:
        """Validate the YAML text of a scenario."""
        try:
            data = _load_plain_yaml(text)
        except (yaml.YAMLError, ValueError, RecursionError) as e:
            return ValidationResult(
                valid=False,
                errors=[f"YAML parsing error: {e}"],
                warnings=[],
                suggestions=["Fix YAML syntax"]
            )
        
        # Validate scenario structure
        errors = []
        warnings = []
        suggestions = []
        
        if not isinstance(data, dict):
            errors.append("YAML file must contain an object at root level")
        else:
            # Check required fields
            if 'name' not in data:
                warnings.append("Missing 'name' field")
            
            if 'entities' not in data:
                errors.append("Missing required 'entities' section")
            elif not isinstance(data['entities'], dict):
                errors.append("'entities' must be an object/dictionary")
            else:
                # Validate entity counts
                for entity, count in data['entities'].items():
                    if not isinstance(count, int) or isinstance(count, bool):
                        errors.append(f"Entity '{entity}' count must be an integer")
                    elif count < 0:
                        errors.append(f"Entity '{entity}' count cannot be negative")
                    elif count > 100000:
                        warnings.append(f"Entity '{entity}' has very large count ({count}) - consider smaller values for testing")
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )