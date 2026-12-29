"""Write Python generator source for each table of an analyzed schema.

Database names reach the emitted code only through ``repr()`` or as identifiers
made by :mod:`test_data_workbench.core.identifiers`. That is what stops a table
or column name from becoming code.
"""

from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional

from jinja2 import Template

from test_data_workbench.core.identifiers import class_name, module_names
from test_data_workbench.core.models import (
    Column, ForeignKey, GeneratorConfig, Relationship, SchemaInfo, Table,
)
from test_data_workbench.core.values import is_supported, kind_of, value_expression


@dataclass
class GeneratorSet:
    """Generated Python source and what is known about it, keyed by table name."""
    generators: Dict[str, str]
    dependencies: Dict[str, List[str]]
    configs: Dict[str, GeneratorConfig]
    fallback_generators: Dict[str, str]
    # Module name for each table: the file name without .py.
    modules: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


_GENERATOR = Template('''\
{% if uses_json %}import json
{% endif %}import random
{% if uses_dates %}from datetime import {{ date_imports }}
{% endif %}from typing import Any, Dict, List, Optional

from faker import Faker

TABLE = {{ table }}
{%- if unique %}

# Columns whose combined values may not repeat.
UNIQUE = {{ unique }}
{%- endif %}


class {{ class_name }}Generator:
    """Generates rows for the table named in TABLE.

    seed: the same seed gives the same rows.
    reference_data: rows of the tables that this one refers to, as
        {table name: [row, ...]}. Without it, foreign keys get placeholder values.
    """

    def __init__(self, reference_data: Optional[Dict[str, List[Any]]] = None, seed: Optional[int] = None):
        self.fake = Faker()
        self.rng = random.Random(seed)
        if seed is not None:
            self.fake.seed_instance(seed)
        self.reference_data = reference_data or {}
        self._count = 0
{%- if unique %}
        self._seen = set()
{%- endif %}
{%- if uses_unused %}
        self._unused = {}
{%- endif %}
{%- if self_refs %}
        self._rows = []
{%- endif %}

    def generate(self, count: int = 1) -> List[Dict[str, Any]]:
        """Return the given number of new rows."""
        return [self._next_row() for _ in range(count)]

    def _next_row(self) -> Dict[str, Any]:
{%- if unique %}
        for _ in range(1000):
            row = self._row(self._count + 1)
            keys = [(columns, tuple(row[c] for c in columns)) for columns in UNIQUE]
            keys = [key for key in keys if None not in key[1]]
            if not any(key in self._seen for key in keys):
                self._seen.update(keys)
                break
        else:
            raise ValueError(f"{TABLE}: no unused values left for {UNIQUE} after {self._count} rows")
{%- else %}
        row = self._row(self._count + 1)
{%- endif %}
        self._count += 1
{%- if self_refs %}
        self._rows.append(row)
{%- endif %}
        return row

    def _row(self, number: int) -> Dict[str, Any]:
{%- for ref in parents %}
        {{ ref.variable }} = self.{{ ref.method }}({{ ref.table }}, {{ ref.column }})
{%- endfor %}
        row = {
{%- for column in columns %}
            {{ column.name }}: {{ column.expression }},
{%- endfor %}
        }
{%- for ref in self_refs %}
        # Refers to this same table: use an earlier row{% if ref.nullable %}, or none{% else %}, or this one{% endif %}.
{%- if ref.nullable %}
        other = self.rng.choice(self._rows) if self._rows and self.rng.random() < 0.7 else None
{%- for column in ref.columns %}
        row[{{ column.name }}] = other[{{ column.target }}] if other else None
{%- endfor %}
{%- else %}
        other = self.rng.choice(self._rows) if self._rows else row
{%- for column in ref.columns %}
        row[{{ column.name }}] = other[{{ column.target }}]
{%- endfor %}
{%- endif %}
{%- endfor %}
        return row
{%- if uses_parent %}

    def _parent(self, table: str, column: str) -> Optional[Dict[str, Any]]:
        """A random row of a referenced table. Plain values stand for the given column."""
        rows = self.reference_data.get(table)
        if not rows:
            return None
        row = self.rng.choice(rows)
        return row if isinstance(row, dict) else {column: row}
{%- endif %}
{%- if uses_unused %}

    def _unused_parent(self, table: str, column: str) -> Optional[Dict[str, Any]]:
        """Like a random row, but each one is used only once."""
        if not self.reference_data.get(table):
            return None
        if table not in self._unused:
            self._unused[table] = self.rng.sample(self.reference_data[table], len(self.reference_data[table]))
        if self._count >= len(self._unused[table]):
            raise ValueError(f"{TABLE}: needs one row of {table} per row, and there are only {self._count}")
        row = self._unused[table][self._count]
        return row if isinstance(row, dict) else {column: row}
{%- endif %}
{%- if uses_date %}

    def _date(self, first_year: int = 2020, last_year: int = 2024) -> date:
        start = date(first_year, 1, 1)
        return start + timedelta(days=self.rng.randrange((date(last_year, 12, 31) - start).days))
{%- endif %}
{%- if uses_datetime %}

    def _datetime(self, first_year: int = 2020, last_year: int = 2024) -> datetime:
        start = datetime(first_year, 1, 1)
        days = (datetime(last_year, 12, 31) - start).days
        return start + timedelta(seconds=self.rng.randrange(days * 86400))
{%- endif %}


if __name__ == "__main__":
    for example in {{ class_name }}Generator(seed=42).generate(5):
        print(example)
''')


class GeneratorFactory:
    """Create a generator for every table of a schema."""

    def create_generators_from_schema(self, schema: SchemaInfo) -> GeneratorSet:
        modules = module_names(table.name for table in schema.tables)
        result = GeneratorSet({}, {}, {}, {}, modules=modules)
        analyzed = schema.table_names

        for table in self.sort_by_dependencies(schema.tables, schema.relationships):
            keys = foreign_keys_of(table, schema)
            module = modules[table.name]
            fallback = self._create_simple_fallback(table, module)
            result.fallback_generators[table.name] = fallback
            result.dependencies[table.name] = list(dict.fromkeys(key.to_table for key in keys))
            result.configs[table.name] = GeneratorConfig(entity_type=table.entity_type, table_name=table.name)

            code = self._create_generator(table, keys, module)
            try:
                compile(code, f"{module}.py", "exec")
            except (SyntaxError, ValueError) as error:
                result.warnings.append(f"{table.name}: using a simplified generator ({error})")
                code = fallback
            result.generators[table.name] = code

            unsupported = [c.name for c in table.columns if not c.generated and not is_supported(c)]
            if unsupported:
                result.warnings.append(
                    f"{table.name}: no specific support for the type of {', '.join(unsupported)}; "
                    "check those values")
            outside = sorted({key.to_table for key in keys} - analyzed)
            if outside:
                result.warnings.append(f"{table.name}: refers to {', '.join(outside)}, which was not analyzed")
            if table.check_constraints:
                result.warnings.append(
                    f"{table.name}: {table.check_constraints} CHECK constraint(s) are not taken into account")
        return result

    def _create_generator(self, table: Table, keys: List[ForeignKey], module: str,
                          by_type_only: bool = False) -> str:
        columns = [column for column in table.columns if not column.generated]
        available = {column.name for column in columns}
        by_name = {column.name: column for column in columns}
        keys = [key for key in keys if set(key.columns) <= available]
        unique = self._unique_sets(table, available)

        parents, self_refs, expressions = [], [], {}
        for key in keys:
            fresh = [c for c in key.columns if c not in expressions]
            if not fresh:
                continue
            nullable = all(by_name[c].nullable for c in key.columns)
            if key.to_table == table.name:
                self_refs.append({
                    "nullable": nullable,
                    "columns": [{"name": repr(c), "target": repr(t)} for c, t in zip(key.columns, key.to_columns)],
                })
                expressions.update({c: "None" for c in fresh})
                continue
            used_once = any(set(key.columns) == set(columns) for columns in unique)
            variable = f"parent_{len(parents) + 1}"
            parents.append({
                "variable": variable,
                "method": "_unused_parent" if used_once else "_parent",
                "table": repr(key.to_table),
                "column": repr(key.to_columns[0]),
            })
            for name, target in zip(key.columns, key.to_columns):
                if name not in expressions:
                    column = by_name[name]
                    placeholder = "None" if nullable else value_expression(_without_name(column))
                    expressions[name] = f"{variable}[{target!r}] if {variable} else {placeholder}"

        sequence = self._sequence_column(table, expressions)
        for column in columns:
            if column.name in expressions:
                continue
            if column.name == sequence:
                expressions[column.name] = "number"
            else:
                expressions[column.name] = value_expression(
                    _without_name(column) if by_type_only else column, table.name)

        # A counter never repeats, so its uniqueness needs no bookkeeping.
        checked = [columns_ for columns_ in unique
                   if sequence not in columns_ and not any(
                       p["method"] == "_unused_parent" and set(columns_) == set(k.columns)
                       for p, k in zip(parents, [k for k in keys if k.to_table != table.name]))]

        body = "\n".join(expressions.values())
        uses_datetime = "self._datetime(" in body
        uses_date = "self._date(" in body
        imports = [name for name, used in
                   (("date", uses_date), ("datetime", uses_datetime), ("timedelta", True)) if used]
        methods = {p["method"] for p in parents}
        return _GENERATOR.render(
            table=repr(table.name),
            class_name=class_name(module),
            columns=[{"name": repr(c.name), "expression": expressions[c.name]} for c in columns],
            unique=repr([tuple(columns_) for columns_ in checked]) if checked else "",
            parents=parents,
            self_refs=self_refs,
            uses_parent="_parent" in methods,
            uses_unused="_unused_parent" in methods,
            uses_json="json.dumps(" in body,
            uses_dates=uses_date or uses_datetime,
            uses_date=uses_date,
            uses_datetime=uses_datetime,
            date_imports=", ".join(imports),
        ) + "\n"

    @staticmethod
    def _unique_sets(table: Table, available: set) -> List[List[str]]:
        """The primary key and every unique constraint, as lists of column names."""
        candidates = [[column.name for column in table.primary_keys]] + [list(s) for s in table.unique_sets]
        result = []
        for names in candidates:
            if names and set(names) <= available and set(names) not in [set(r) for r in result]:
                result.append(names)
        return result

    @staticmethod
    def _sequence_column(table: Table, taken: Dict[str, str]) -> Optional[str]:
        """The integer key column to number 1, 2, 3 and so on."""
        for column in table.primary_keys:
            if kind_of(column) == "integer" and column.name not in taken and not column.generated:
                return column.name
        return None

    @staticmethod
    def _create_simple_fallback(table: Table, module: str = "") -> str:
        """A generator that looks only at types, for when the full one cannot be used."""
        module = module or module_names([table.name])[table.name]
        return GeneratorFactory()._create_generator(table, [], module, by_type_only=True)

    @staticmethod
    def _to_class_name(table_name: str) -> str:
        return class_name(module_names([table_name])[table_name])

    @staticmethod
    def sort_by_dependencies(tables: List[Table], relationships: List[Relationship]) -> List[Table]:
        """Order tables so that parents come before the tables that refer to them.

        A cycle has no such order; it is broken at the first table reached twice.
        Uses its own stack, so a long chain of tables cannot exhaust Python's.
        """
        by_name = {table.name: table for table in tables}
        parents = {name: [] for name in by_name}
        for relationship in relationships:
            if relationship.from_table in parents and relationship.to_table in by_name:
                parents[relationship.from_table].append(relationship.to_table)

        ordered, visited = [], set()
        for start in by_name:
            stack = [(start, iter(parents[start]))] if start not in visited else []
            visited.add(start)
            while stack:
                name, remaining = stack[-1]
                parent = next((p for p in remaining if p not in visited), None)
                if parent is None:
                    ordered.append(by_name[name])
                    stack.pop()
                else:
                    visited.add(parent)
                    stack.append((parent, iter(parents[parent])))
        return ordered


def foreign_keys_of(table: Table, schema: SchemaInfo) -> List[ForeignKey]:
    """A table's foreign keys; single-column relationships fill in for hand-built schemas."""
    if table.foreign_key_sets:
        return table.foreign_key_sets
    return [ForeignKey([r.from_column], r.to_table, [r.to_column])
            for r in schema.relationships if r.from_table == table.name]


def _without_name(column: Column) -> Column:
    """A copy whose value depends on the type alone."""
    return replace(column, name="value")
