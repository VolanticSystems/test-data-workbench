"""Write Python generator source for each table of an analyzed schema.

Database names reach the emitted code only through ``repr()`` or as identifiers
made by :mod:`test_data_workbench.core.identifiers`. That is what stops a table
or column name from becoming code.
"""

import heapq
from dataclasses import dataclass, field, replace
from typing import AbstractSet, Dict, List, Optional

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
{% if can_run_out %}import warnings
{% endif %}{% if uses_dates %}from datetime import {{ date_imports }}
{% endif %}from typing import Any, Dict, List, Optional

from faker import Faker

TABLE = {{ table }}
{%- if unique %}

# Columns whose combined values may not repeat.
UNIQUE = {{ unique }}
{%- endif %}
{%- if unique %}


def comparable(value: Any) -> Any:
    """A form in which values that a database may consider equal are equal."""
    if isinstance(value, list):
        return tuple(comparable(item) for item in value)
    return value.casefold() if isinstance(value, str) else value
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
{%- if optional %}
        self._full = True
        self._patience = 300
{%- endif %}
{%- if uses_unused %}
        self._unused = {}
{%- endif %}
{%- if uses_matching %}
        self._index = {}
{%- endif %}
{%- if self_refs %}
        self._rows = []
{%- endif %}
{%- if uses_groups %}
        self._groups = {}
{%- endif %}

    def generate(self, count: int = 1) -> List[Dict[str, Any]]:
        """Return the given number of new rows, or fewer, with a warning, if unique values run out."""
        rows = []
        for _ in range(count):
{%- if can_run_out %}
            try:
                rows.append(self._next_row())
            except LookupError as reason:
                warnings.warn(f"{TABLE}: made {len(rows)} of {count} rows: {reason}", stacklevel=2)
                break
{%- else %}
            rows.append(self._next_row())
{%- endif %}
        return rows

    def _next_row(self) -> Dict[str, Any]:
{%- if unique or uses_matching %}
        for attempt in range(1000):
{%- if optional %}
            # When values run out, leave optional references empty.
            self._full = attempt < self._patience
{%- endif %}
            row = self._row(self._count + 1)
{%- if uses_matching %}
            if row is None:
                continue
{%- endif %}
{%- if unique %}
            keys = [(columns, tuple(comparable(row[c]) for c in columns)) for columns in UNIQUE]
            keys = [key for key in keys if None not in key[1]]
            if not any(key in self._seen for key in keys):
                self._seen.update(keys)
{%- if optional %}
                if not self._full:
                    self._patience = max(2, self._patience // 2)
{%- endif %}
                break
{%- else %}
            break
{%- endif %}
        else:
            raise LookupError(f"no {{ "unused values left for " if unique else "" }}{% if unique %}{UNIQUE}{% else %}rows of the referenced tables fit together{% endif %}")
{%- else %}
        row = self._row(self._count + 1)
{%- endif %}
        self._count += 1
{%- if self_refs %}
        self._rows.append(row)
{%- endif %}
{%- for ref in self_refs if ref.shared %}
        self._groups.setdefault(({% for c in ref.shared %}{{ c.target }}, {% endfor %}{% for c in ref.shared %}row[{{ c.target }}], {% endfor %}), []).append(row)
{%- endfor %}
        return row

    def _row(self, number: int) -> {% if uses_matching %}Optional[Dict[str, Any]]{% else %}Dict[str, Any]{% endif %}:
{%- for ref in parents %}
        {{ ref.variable }} = {% if optional and not ref.required %}self._full and {% endif %}self.{{ ref.method }}({{ ref.table }}, {{ ref.column }}{% if ref.method == '_unused_parent' %}, {{ ref.required }}{% endif %}{% if ref.matching %}, {{ ref.matching }}{% endif %})
{%- if ref.matching and ref.required %}
        if {{ ref.variable }} is None and self.reference_data.get({{ ref.table }}):
            return None  # Nothing fits the values chosen above; try others.
{%- endif %}
{%- endfor %}
        row = {
{%- for column in columns %}
            {{ column.name }}: {{ column.expression }},
{%- endfor %}
        }
{%- for ref in self_refs %}
        # Refers to this same table: use an earlier row{% if ref.nullable %}, or none{% else %}, or this one{% endif %}.
{%- if ref.shared %}
        rows = self._groups.get(({% for c in ref.shared %}{{ c.target }}, {% endfor %}{% for c in ref.shared %}row[{{ c.name }}], {% endfor %}), [])
{%- else %}
        rows = self._rows
{%- endif %}
{%- if ref.nullable %}
        other = self.rng.choice(rows) if rows and {% if optional %}self._full and {% endif %}self.rng.random() < 0.7 else None
        if other:
{%- for column in ref.columns %}
            row[{{ column.name }}] = other[{{ column.target }}]
{%- endfor %}
{%- else %}
        other = self.rng.choice(rows) if rows else row
{%- for column in ref.columns %}
        row[{{ column.name }}] = other[{{ column.target }}]
{%- endfor %}
{%- endif %}
{%- endfor %}
        return row
{%- if uses_parent %}

    def _parent(self, table: str, column: str{% if uses_matching %}, matching: Optional[Dict[str, Any]] = None{% endif %}) -> Optional[Dict[str, Any]]:
        """A random row of a referenced table{% if uses_matching %} that has the given values{% endif %}. Plain values stand for the given column."""
        rows = self.reference_data.get(table)
{%- if uses_matching %}
        if rows and matching and None not in matching.values():
            key = (table, *matching)
            if key not in self._index:
                self._index[key] = {}
                for row in rows:
                    self._index[key].setdefault(tuple(row[c] for c in matching), []).append(row)
            rows = self._index[key].get(tuple(matching.values()))
{%- endif %}
        if not rows:
            return None
        row = self.rng.choice(rows)
        return row if isinstance(row, dict) else {column: row}
{%- endif %}
{%- if uses_unused %}

    def _unused_parent(self, table: str, column: str, required: bool) -> Optional[Dict[str, Any]]:
        """Like a random row, but each one is used only once."""
        if not self.reference_data.get(table):
            return None
        if table not in self._unused:
            self._unused[table] = self.rng.sample(self.reference_data[table], len(self.reference_data[table]))
        if self._count >= len(self._unused[table]):
            if not required:
                return None
            raise LookupError(f"needs one row of {table} per row, and there are only {self._count}")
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

        result.warnings += schema.analysis_metadata.get("notes", [])
        placed = set()
        for table in self.sort_by_dependencies(schema.tables, schema.relationships):
            keys = foreign_keys_of(table, schema)
            module = modules[table.name]
            fallback = self._create_simple_fallback(table, module)
            result.fallback_generators[table.name] = fallback
            result.dependencies[table.name] = list(dict.fromkeys(key.to_table for key in keys))
            result.configs[table.name] = GeneratorConfig(entity_type=table.entity_type, table_name=table.name)

            code = self._create_generator(table, keys, module, later=analyzed - placed - {table.name})
            placed.add(table.name)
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
            result.warnings += [f"{table.name}: {note}" for note in table.notes]
            computed = {column.name for column in table.columns if column.generated}
            for names in table.unique_sets:
                if computed & set(names):
                    result.warnings.append(
                        f"{table.name}: the database computes {', '.join(sorted(computed & set(names)))}, "
                        "and large scenarios may repeat its values although they must be unique")
            if table.check_constraints:
                result.warnings.append(
                    f"{table.name}: {table.check_constraints} CHECK constraint(s) are not taken into account")
        return result

    def _create_generator(self, table: Table, keys: List[ForeignKey], module: str,
                          by_type_only: bool = False, later: AbstractSet[str] = frozenset()) -> str:
        columns = [column for column in table.columns if not column.generated]
        available = {column.name for column in columns}
        by_name = {column.name: column for column in columns}
        keys = [key for key in keys if set(key.columns) <= available]
        unique = self._unique_sets(table, available)

        parents, self_refs, expressions = [], [], {}
        # A reference to a table that is generated later stays empty where it may.
        # Its other columns are left to the keys that share them.
        waiting = [k for k in keys if k.to_table in later and any(by_name[c].nullable for c in k.columns)]
        keys = [k for k in keys if k not in waiting]
        elsewhere = {c for k in keys for c in k.columns}
        for key in waiting:
            empty = [c for c in key.columns if by_name[c].nullable]
            expressions.update({c: "None" for c in empty if c not in elsewhere or len(empty) == 1})

        # Several keys can share a column, such as a tenant. Required keys settle
        # it, wider ones first; optional keys then follow it, or stay empty.
        for key in sorted(keys, key=lambda k: (
                k.to_table == table.name, any(by_name[c].nullable for c in k.columns), -len(k.columns))):
            pairs = list(zip(key.columns, key.to_columns))
            fresh = [c for c in key.columns if c not in expressions]
            if not fresh:
                continue
            shared = [(c, t) for c, t in pairs if c not in fresh]
            # One null is enough to make a whole reference optional.
            nullable = any(by_name[c].nullable for c in fresh)

            def without_parent(name: str) -> str:
                column = by_name[name]
                return "None" if nullable and column.nullable else value_expression(_without_name(column))

            if key.to_table == table.name:
                self_refs.append({
                    "nullable": nullable,
                    "columns": [{"name": repr(c), "target": repr(t)} for c, t in pairs if c in fresh],
                    "shared": [{"name": repr(c), "target": repr(t)} for c, t in shared],
                })
                expressions.update({c: without_parent(c) for c in fresh})
                continue

            used_once = not shared and any(set(key.columns) == set(columns) for columns in unique)
            variable = f"parent_{len(parents) + 1}"
            settled = {c: p["values"][c] for p in parents for c in p["values"]}
            matching = {t: settled[c] for c, t in shared if c in settled}
            parents.append({
                "variable": variable,
                "method": "_unused_parent" if used_once else "_parent",
                "table": repr(key.to_table),
                "column": repr(key.to_columns[0]),
                "matching": "{" + ", ".join(f"{t!r}: {source}" for t, source in matching.items()) + "}" if matching else "",
                "required": not nullable,
                # Only the columns this key settles; those it shares keep their first source.
                "values": {c: f"{variable}[{t!r}] if {variable} else None" for c, t in pairs if c in fresh},
                "columns": key.columns,
            })
            for name, target in pairs:
                if name in fresh:
                    expressions[name] = f"{variable}[{target!r}] if {variable} else {without_parent(name)}"

        sequence = self._sequence_column(table, expressions)
        for column in columns:
            if column.name in expressions:
                continue
            if column.name == sequence or column.identity_always:
                expressions[column.name] = "number"
            else:
                expressions[column.name] = value_expression(
                    _without_name(column) if by_type_only else column, table.name)

        # A counter never repeats, so its uniqueness needs no bookkeeping.
        once = [set(p["columns"]) for p in parents if p["method"] == "_unused_parent"]
        checked = [names for names in unique if sequence not in names and set(names) not in once]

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
            optional=(bool(checked) or any(p["matching"] for p in parents)) and (
                any(not p["required"] for p in parents) or any(r["nullable"] for r in self_refs)),
            uses_groups=any(r["shared"] for r in self_refs),
            can_run_out=bool(checked) or "_unused_parent" in methods or any(p["matching"] for p in parents),
            uses_matching=any(p["matching"] for p in parents),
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

        A cycle has no such order. It is broken at a reference that may be null,
        if there is one; a cycle of required references cannot be filled.
        """
        position = {table.name: number for number, table in enumerate(tables)}
        pending = {name: {} for name in position}  # table -> {parent: is it required}
        children = {name: set() for name in position}
        for rel in relationships:
            if rel.from_table in position and rel.to_table in position and rel.from_table != rel.to_table:
                parents = pending[rel.from_table]
                parents[rel.to_table] = parents.get(rel.to_table, False) or rel.required
                children[rel.to_table].add(rel.from_table)

        ordered = []
        ready = [position[name] for name, parents in pending.items() if not parents]
        heapq.heapify(ready)
        left = dict.fromkeys(position)
        while left:
            if ready:
                name = tables[heapq.heappop(ready)].name
            else:
                name = _where_to_break(pending, next(iter(left)), left)
            if name not in left:
                continue
            del left[name]
            pending[name] = {}
            ordered.append(tables[position[name]])
            for child in children[name]:
                if child in left and pending[child].pop(name, None) is not None and not pending[child]:
                    heapq.heappush(ready, position[child])
        return ordered


def _where_to_break(pending: Dict[str, Dict[str, bool]], start: str, left: Dict[str, None]) -> str:
    """A table of a cycle to place before its parents, preferably one that can do without them."""
    path = [start]
    while True:
        parent = next(iter(pending[path[-1]]))
        if parent in path:
            cycle = path[path.index(parent):]
            break
        path.append(parent)
    for candidates in (cycle, left):
        for name in candidates:
            if not any(pending[name].values()):
                return name
    return cycle[0]


def foreign_keys_of(table: Table, schema: SchemaInfo) -> List[ForeignKey]:
    """A table's foreign keys; single-column relationships fill in for hand-built schemas."""
    if table.foreign_key_sets:
        return table.foreign_key_sets
    return [ForeignKey([r.from_column], r.to_table, [r.to_column])
            for r in schema.relationships if r.from_table == table.name]


def _without_name(column: Column) -> Column:
    """A copy whose value depends on the type alone."""
    return replace(column, name="value")
