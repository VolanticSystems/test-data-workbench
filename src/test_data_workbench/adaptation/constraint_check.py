"""Run generated code and check its rows against the schema.

Checked: primary keys and unique constraints (composite ones too), required
columns, foreign keys, text lengths, allowed values and basic types. Not
checked: CHECK constraints, triggers and anything else only the database knows.
"""

import warnings
import zlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from test_data_workbench.adaptation.generator_factory import GeneratorFactory, foreign_keys_of
from test_data_workbench.core.models import Column, SchemaInfo, Table
from test_data_workbench.core.values import kind_of, length_of

Dataset = Dict[str, List[Dict[str, Any]]]


@dataclass
class ConstraintCheckResult:
    """Outcome of :func:`check_constraints`. One check covers one rule for a whole table."""
    checks_passed: int = 0
    checks_failed: int = 0
    violations: List[str] = field(default_factory=list)
    tables_with_violations: Set[str] = field(default_factory=set)

    @property
    def total_checks(self) -> int:
        return self.checks_passed + self.checks_failed

    @property
    def all_passed(self) -> bool:
        return self.checks_failed == 0

    def summary_line(self) -> str:
        if self.checks_failed:
            return f"Constraint check: {self.checks_passed} checks passed, {self.checks_failed} failed"
        return f"Constraint check: {self.checks_passed} checks passed"

    def record(self, table: str, problem: Optional[str]) -> None:
        if problem is None:
            self.checks_passed += 1
        else:
            self.checks_failed += 1
            self.violations.append(f"{table}: {problem}")
            self.tables_with_violations.add(table)


def check_constraints(schema: SchemaInfo, dataset: Dataset) -> ConstraintCheckResult:
    """Check generated rows. Tables without rows in the dataset are skipped."""
    result = ConstraintCheckResult()
    for table in schema.tables:
        rows = dataset.get(table.name)
        if not rows:
            continue
        columns = [column for column in table.columns if not column.generated]

        key = [column.name for column in table.primary_keys if not column.generated]
        if key and len(key) == len(table.primary_keys):
            result.record(table.name, _duplicates(rows, key, "primary key"))
        for names in table.unique_sets:
            if set(names) <= {column.name for column in columns} and set(names) != set(key):
                result.record(table.name, _duplicates(rows, names, "unique constraint"))

        for column in columns:
            if not column.nullable:
                missing = sum(1 for row in rows if row.get(column.name) is None)
                result.record(table.name, f"{column.name} is required, and empty in {missing} rows" if missing else None)
            result.record(table.name, _type_problem(column, rows))

        for foreign_key in foreign_keys_of(table, schema):
            parents = dataset.get(foreign_key.to_table)
            if not parents:
                continue
            known = {tuple(parent.get(c) for c in foreign_key.to_columns) for parent in parents}
            used = [tuple(row.get(c) for c in foreign_key.columns) for row in rows]
            wrong = sum(1 for value in used if None not in value and value not in known)
            result.record(table.name, (
                f"{', '.join(foreign_key.columns)} refers to missing rows of {foreign_key.to_table} in {wrong} rows"
                if wrong else None))
    return result


def _duplicates(rows: List[Dict[str, Any]], names: List[str], label: str) -> Optional[str]:
    values = [tuple(_hashable(row.get(name)) for name in names) for row in rows]
    values = [value for value in values if None not in value]
    repeated = len(values) - len(set(values))
    return f"{label} ({', '.join(names)}) repeats in {repeated} rows" if repeated else None


def _hashable(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_hashable(item) for item in value)
    return value.casefold() if isinstance(value, str) else value


_PYTHON_TYPES = {
    "integer": int, "numeric": (int, float), "float": (int, float), "boolean": (bool, int),
    "string": str, "array": list, "binary": bytes,
}


def _type_problem(column: Column, rows: List[Dict[str, Any]]) -> Optional[str]:
    values = [row.get(column.name) for row in rows if row.get(column.name) is not None]
    if column.enum_values:
        wrong = [value for value in values if value not in column.enum_values]
        return f"{column.name} has values outside its allowed list in {len(wrong)} rows" if wrong else None

    kind = kind_of(column)
    expected = _PYTHON_TYPES.get(kind)
    if expected:
        wrong = [value for value in values if not isinstance(value, expected)]
        if wrong:
            return f"{column.name} is {column.data_type}, and holds {type(wrong[0]).__name__} values in {len(wrong)} rows"
    limit = length_of(column)
    if kind == "string" and limit is not None:
        wrong = [value for value in values if len(value) > limit]
        if wrong:
            return f"{column.name} allows {limit} characters, and is longer in {len(wrong)} rows"
    if kind == "numeric" and column.precision is not None:
        bound = 10 ** (column.precision - (column.scale or 0))
        wrong = [value for value in values if abs(value) >= bound]
        if wrong:
            return f"{column.name} is {column.data_type}, and is too large in {len(wrong)} rows"
    return None


def run_generators(
    schema: SchemaInfo,
    generated_code: Dict[str, str],
    counts: Dict[str, int],
    seed: Optional[int] = None,
) -> Tuple[Dataset, Dict[str, str], Dict[str, str]]:
    """Run generators for the tables in ``counts``, parents first, in memory.

    Returns the rows, the reason for each table that has none, and the reason
    for each table that has fewer than asked for.
    """
    dataset: Dataset = {}
    errors: Dict[str, str] = {}
    short: Dict[str, str] = {}
    reference_data: Dataset = {}

    for table in GeneratorFactory.sort_by_dependencies(schema.tables, schema.relationships):
        if table.name not in counts:
            continue
        code = generated_code.get(table.name)
        if not code:
            errors[table.name] = "no generator"
            continue
        absent = [name for name in required_parents(table, schema) if not dataset.get(name)]
        if absent and counts[table.name]:
            errors[table.name] = f"needs rows of {', '.join(absent)} first"
            continue
        try:
            namespace: Dict[str, Any] = {"__name__": "generated"}
            exec(compile(code, "<generated>", "exec"), namespace)
            generator = next(
                value for name, value in namespace.items()
                if isinstance(value, type) and name.endswith("Generator"))
            with warnings.catch_warnings():
                # Generated code warns when it runs out of values; the counts show it too.
                warnings.simplefilter("ignore")
                rows = generator(reference_data=reference_data, seed=seed_for(seed, table.name)).generate(
                    counts[table.name])
        except Exception as error:
            errors[table.name] = str(error) or type(error).__name__
            continue
        if len(rows) < counts[table.name]:
            reason = f"only {len(rows)} of {counts[table.name]} rows fit its unique keys and references"
            if not rows:
                errors[table.name] = reason
                continue
            short[table.name] = reason
        dataset[table.name] = rows
        reference_data[table.name] = rows
    return dataset, errors, short


def required_parents(table: Table, schema: SchemaInfo) -> List[str]:
    """Analyzed tables that must have rows before this one can."""
    nullable = {column.name for column in table.columns if column.nullable}
    return sorted({key.to_table for key in foreign_keys_of(table, schema)
                   if key.to_table != table.name and key.to_table in schema.table_names
                   and not nullable & set(key.columns)})


def seed_for(seed: Optional[int], table_name: str) -> Optional[int]:
    """A different seed for each table, so that tables do not repeat each other's values."""
    return None if seed is None else zlib.crc32(f"{seed}:{table_name}".encode("utf-8"))


def generate_sample_dataset(
    schema: SchemaInfo, generated_code: Dict[str, str], sample_size: int = 20,
) -> Dataset:
    """The same number of rows for every table; tables that fail are left out."""
    return run_generators(schema, generated_code, {t.name: sample_size for t in schema.tables}, seed=0)[0]
