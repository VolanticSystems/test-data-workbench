"""Write starting templates, guides and the runner script that go with the generators."""

from typing import Dict, List, Optional

from jinja2 import Template

from .identifiers import class_name, markdown_code, module_name, module_names
from .models import Column, ConstraintType, SchemaInfo, Table
from .values import kind_of, value_expression

_STARTER = Template('''\
"""Starting point for a generator you write yourself ({{ level }}).

{{ purpose }}
"""

{% if uses_json %}import json
{% endif %}import random
from datetime import date, datetime, timedelta
from typing import Any, Dict, {% if level == "advanced" %}Iterator, {% endif %}List, Optional

from faker import Faker


class {{ class_name }}Generator:
    """Generates example rows. Change the expressions in _row to suit your table."""

    def __init__(self, {% if level != "beginner" %}reference_data: Optional[Dict[str, List[Any]]] = None, {% endif %}seed: Optional[int] = None):
        self.fake = Faker()
        self.rng = random.Random(seed)
        if seed is not None:
            self.fake.seed_instance(seed)
{%- if level != "beginner" %}
        self.reference_data = reference_data or {}
{%- endif %}
        self._count = 0

    def generate(self, count: int = 1) -> List[Dict[str, Any]]:
        """Return the given number of new rows."""
{%- if level == "advanced" %}
        return [row for batch in self.generate_batches(count) for row in batch]

    def generate_batches(self, count: int, size: int = 1000) -> Iterator[List[Dict[str, Any]]]:
        """Yield rows in batches, so that large volumes need little memory."""
        for start in range(0, count, size):
            yield [self._next_row() for _ in range(min(size, count - start))]
{%- else %}
        return [self._next_row() for _ in range(count)]
{%- endif %}

    def _next_row(self) -> Dict[str, Any]:
        self._count += 1
        return self._row(self._count)

    def _row(self, number: int) -> Dict[str, Any]:
        return {
{%- for column in columns %}
            {{ column.name }}: {{ column.expression }},
{%- endfor %}
        }
{%- if level != "beginner" %}

    def _reference(self, table: str, column: str = "id") -> Any:
        """A value from a referenced table, for example 'user_id': self._reference('users')."""
        rows = self.reference_data.get(table)
        if not rows:
            return None
        row = self.rng.choice(rows)
        return row[column] if isinstance(row, dict) else row
{%- endif %}

    def _date(self, first_year: int = 2020, last_year: int = 2024) -> date:
        start = date(first_year, 1, 1)
        return start + timedelta(days=self.rng.randrange((date(last_year, 12, 31) - start).days))

    def _datetime(self, first_year: int = 2020, last_year: int = 2024) -> datetime:
        start = datetime(first_year, 1, 1)
        days = (datetime(last_year, 12, 31) - start).days
        return start + timedelta(seconds=self.rng.randrange(days * 86400))


if __name__ == "__main__":
    for example in {{ class_name }}Generator(seed=42).generate(5):
        print(example)
''')

_PURPOSES = {
    "beginner": "One class and one row at a time.",
    "intermediate": "Adds foreign keys, filled from rows of the tables they refer to.",
    "advanced": "Adds foreign keys and batches, for volumes that do not fit in memory.",
}

_README = Template('''\
# Test data generators for {{ database }}

Written by [Test Data Workbench](https://github.com/VolanticSystems/test-data-workbench)
from the structure of the database. The code is yours to edit and commit.

## Generate a complete data set

```bash
pip install faker pyyaml
python generate.py --scenario testing --format json --seed 42
```

This runs every generator, parent tables first, so that foreign keys refer to
rows that exist, and writes one file per table to `data/json/`. Formats are
`json`, `csv` and `sql`. The same seed gives the same data.

Load the files in name order, into tables that are empty: keys count from 1, so
they would collide with rows that are already there.

## Generate one table

```python
from generators.{{ first.module }} import {{ first.class_name }}Generator

for row in {{ first.class_name }}Generator(seed=42).generate(5):
    print(row)
```

On its own, a table with foreign keys gets placeholder values in them. Pass the
rows of the tables it refers to as `reference_data={"table": rows}` to link them.

## Contents

- `generate.py`: runs all generators for a scenario
- `generators/`: one generator per table
- `generators/templates/`: starting points for writing your own
- `scenarios/`: row counts for different data volumes; edit them freely
- `config.yaml`: a summary of the analyzed structure
- `CONTRIBUTING.md`: how to change or add a generator

## Tables

| Table | Generator | Columns |
|---|---|---|
{%- for table in tables %}
| {{ table.name }} | `generators/{{ table.module }}.py` | {{ table.columns }} |
{%- endfor %}

If the database changes, run `tdw deploy` into a new directory and compare the
two, so that your own edits are not lost.
''')

_CONTRIBUTING = '''\
# Contributing a New Generator

## Quick Start
1. Copy the closest template from `generators/templates/` into `generators/`
2. Adjust how each column is produced
3. Check its structure: `tdw validate generators/your_generator.py`
4. Run it: `python generators/your_generator.py`

## What a Generator Needs
- A class whose name ends in `Generator`, with a `generate(count)` method that
  returns a list of dictionaries
- For repeatable output, a `seed` argument, as in the templates
- For foreign keys, a `reference_data` argument, as in the intermediate template

To include it in complete data sets, add its table to `ORDER` in `generate.py`,
after the tables it refers to, and to the scenarios.
'''

_RUNNER = Template('''\
"""Generate linked data for every table.

    python generate.py --scenario testing --format json --seed 42
"""

import argparse
import csv
import importlib
import json
import sys
import warnings
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent

# (table, module, class), parents before the tables that refer to them.
ORDER = {{ order }}

# Tables with a column that PostgreSQL numbers itself, unless told to use ours.
IDENTITY = {{ identity }}

# The key column that counts 1, 2, 3, for tables that have one.
SEQUENCE = {{ sequence }}

# Tables that must have rows before the named one can.
REQUIRED = {{ required }}

POSTGRESQL = {{ postgresql }}
SCHEMA = {{ schema }}


def generate(counts, seed=None):
    """Return ({table: rows}, {table: reason it has none, or too few}) for the tables in counts."""
    data, reference, problems = {}, {}, {}
    for table, module, class_name in ORDER:
        count = counts.get(table, 0)
        if not count:
            continue
        absent = [parent for parent in REQUIRED.get(table, []) if not data.get(parent)]
        if absent:
            problems[table] = f"needs rows of {', '.join(absent)}"
            continue
        # A seed of its own, so that tables do not repeat each other's values.
        own_seed = None if seed is None else zlib.crc32(f"{seed}:{table}".encode("utf-8"))
        try:
            generator = getattr(importlib.import_module(f"generators.{module}"), class_name)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                data[table] = generator(reference_data=reference, seed=own_seed).generate(count)
        except Exception as error:
            problems[table] = f"{type(error).__name__}: {error}"
            continue
        if len(data[table]) < count:
            problems[table] = "; ".join(str(w.message) for w in caught) or f"made only {len(data[table])} rows"
        reference[table] = data[table]
    return data, problems


def as_text(value):
    """A value as the text a database accepts for it."""
    if isinstance(value, bytes):
        return ("\\\\x" if POSTGRESQL else "") + value.hex()
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, timedelta)):
        return str(value)
    if isinstance(value, list):
        if not POSTGRESQL:
            return json.dumps(value, default=as_text)
        quoted = ('"' + str(as_text(v)).replace("\\\\", "\\\\\\\\").replace('"', '\\\\"') + '"' for v in value)
        return "{" + ",".join(quoted) + "}"
    return value


def sql_literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, bytes) and not POSTGRESQL:
        return f"X'{value.hex()}'"
    return "'" + str(as_text(value)).replace("'", "''") + "'"


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def write(path, table, rows, file_format):
    with open(path, "w", encoding="utf-8", newline="") as file:
        if file_format == "json":
            json.dump(rows, file, indent=2, default=as_text)
        elif file_format == "csv":
            writer = csv.DictWriter(file, fieldnames=list(rows[0]) if rows else [])
            writer.writeheader()
            writer.writerows({k: as_text(v) for k, v in row.items()} for row in rows)
        else:
            target = f"{quote(SCHEMA)}.{quote(table)}" if SCHEMA else quote(table)
            for row in rows:
                if not row:
                    file.write(f"INSERT INTO {target} DEFAULT VALUES;\\n")
                    continue
                columns = ", ".join(quote(c) for c in row)
                values = ", ".join(sql_literal(v) for v in row.values())
                override = "OVERRIDING SYSTEM VALUE " if table in IDENTITY else ""
                file.write(f"INSERT INTO {target} ({columns}) {override}VALUES ({values});\\n")
            if POSTGRESQL and rows and table in SEQUENCE:
                # So that the next row the database numbers itself does not collide.
                last = max(row[SEQUENCE[table]] for row in rows)
                file.write(f"SELECT setval(pg_get_serial_sequence({sql_literal(target)}, "
                           f"{sql_literal(SEQUENCE[table])}), {last});\\n")


def main():
    parser = argparse.ArgumentParser(description="Generate linked data for every table.")
    parser.add_argument("--scenario", default="testing", help="name of a file in scenarios/ (default: testing)")
    parser.add_argument("--format", choices=["json", "csv", "sql"], default="json")
    parser.add_argument("--output", type=Path, help="directory to write to (default: data/FORMAT here)")
    parser.add_argument("--seed", type=int, help="the same seed gives the same data")
    args = parser.parse_args()

    scenario = HERE / "scenarios" / f"{args.scenario}.yaml"
    if not scenario.is_file():
        parser.error(f"no such scenario: {scenario}")
    try:
        content = yaml.safe_load(scenario.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        parser.error(f"{scenario.name} is not valid YAML: {error}")
    counts = content.get("entities") if isinstance(content, dict) else None
    if not isinstance(counts, dict):
        parser.error(f"{scenario.name} needs an 'entities' section that gives a number for each table")
    known = {table for table, _, _ in ORDER}
    for table, count in counts.items():
        if table not in known:
            parser.error(f"{scenario.name}: there is no table {table!r}")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            parser.error(f"{scenario.name}: the count for {table!r} must be a whole number, not {count!r}")

    data, problems = generate(counts, args.seed)
    output = args.output or HERE / "data" / args.format
    output.mkdir(parents=True, exist_ok=True)
    # Numbered, so that loading the files in name order loads parents first.
    digits = max(3, len(str(len(ORDER))))
    for position, (table, module, _) in enumerate(ORDER, 1):
        path = output / f"{position:0{digits}d}_{module}.{args.format}"
        if data.get(table):
            write(path, table, data[table], args.format)
        else:
            path.unlink(missing_ok=True)  # From an earlier run.
    print(f"{sum(len(rows) for rows in data.values())} rows for {len(data)} tables in {output}")
    for table, reason in problems.items():
        print(f"Problem with {table!a}: {reason}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
''')


class TeamTemplateGenerator:
    """Create the text files that accompany generated code."""

    def __init__(self):
        self.skill_levels = {
            "beginner": {
                "description": "The simplest working generator",
                "safe_areas": ["column expressions"],
            },
            "intermediate": {
                "description": "Adds foreign keys",
                "safe_areas": ["column expressions", "references to other tables"],
            },
            "advanced": {
                "description": "Adds foreign keys and batches for large volumes",
                "safe_areas": ["column expressions", "references to other tables", "batching"],
            },
        }

    def create_generator_template(self, entity_type: str, table: Optional[Table] = None,
                                  skill_level: str = "beginner") -> str:
        """A small working generator to copy and change."""
        columns = table.columns if table else [
            Column("id", "integer", nullable=False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("name", "varchar(100)", nullable=False),
            Column("created_at", "timestamp", nullable=False),
        ]
        integer_key = next(
            (c.name for c in columns if c.is_primary_key and "int" in value_expression(c).lower()), None)
        rendered = []
        for column in columns:
            if column.generated:
                continue
            if column.name == integer_key:
                expression = "number"
            elif column.is_foreign_key and skill_level != "beginner":
                expression = "None"  # to be replaced with self._reference(...)
            else:
                expression = value_expression(column, table.name if table else entity_type)
            rendered.append({"name": repr(column.name), "expression": expression})
        return _STARTER.render(
            level=skill_level,
            purpose=_PURPOSES[skill_level],
            class_name=class_name(module_name(entity_type)),
            columns=rendered,
            uses_json=any("json.dumps(" in c["expression"] for c in rendered),
        ) + "\n"

    def create_contribution_template(self, area: str = "generator", skill_level: str = "beginner") -> str:
        """How to write or change a generator."""
        return _CONTRIBUTING

    def create_readme_template(self, schema_info: SchemaInfo) -> str:
        """README for the output directory. Describes structure only, never data."""
        modules = module_names(table.name for table in schema_info.tables)
        tables: List[Dict] = [
            {
                # A pipe would end the table cell.
                "name": markdown_code(table.name).replace("|", "\\|"),
                "module": modules[table.name],
                "class_name": class_name(modules[table.name]),
                "columns": len(table.columns),
            }
            for table in schema_info.tables
        ]
        return _README.render(
            database=markdown_code(schema_info.database_name),
            tables=tables,
            first=tables[0] if tables else {"module": "table", "class_name": "Table"},
        ) + "\n"

    def create_runner(self, schema_info: SchemaInfo, ordered: List[Table],
                      required: Dict[str, List[str]]) -> str:
        """The generate.py script for the output directory."""
        modules = module_names(table.name for table in schema_info.tables)
        order = [(t.name, modules[t.name], f"{class_name(modules[t.name])}Generator") for t in ordered]
        references = {t.name: {c for key in t.foreign_key_sets for c in key.columns} for t in ordered}
        sequence = {}
        for t in ordered:
            for c in t.primary_keys:
                if kind_of(c) == "integer" and c.name not in references[t.name]:
                    sequence.setdefault(t.name, c.name)
        return _RUNNER.render(
            order="[\n" + "".join(f"    {entry!r},\n" for entry in order) + "]",
            identity=repr([t.name for t in ordered if any(c.identity_always for c in t.columns)]),
            sequence=repr(sequence),
            required=repr({name: parents for name, parents in required.items() if parents}),
            schema=repr(schema_info.analysis_metadata.get("schema")),
            postgresql=repr(schema_info.analysis_metadata.get("dialect") == "postgresql"),
        ) + "\n"
