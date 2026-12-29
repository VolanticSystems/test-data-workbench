"""Random schemas with every mix of keys, to find what nobody thought to write a test for.

Tables may belong to a tenant (a composite key), refer to each other in cycles,
and combine references with unique keys. The rows must go into a real database.
To try others: change FIRST, or run with more schemas.
"""

import asyncio
import random
import sqlite3

import pytest

from test_data_workbench.adaptation.config_builder import ConfigurationBuilder
from test_data_workbench.adaptation.constraint_check import check_constraints, run_generators
from test_data_workbench.adaptation.generator_factory import GeneratorFactory
from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer
from test_data_workbench.cli.demo import connection_string_for

NAMES = ["users", "orders", "products", "reviews", "teams", "regions", "logs", "slots"]
FIRST, SCHEMAS = 10_000, 60


def random_ddl(seed):
    rng = random.Random(seed)
    tables = rng.sample(NAMES, rng.randint(2, 6))
    by_tenant = {table: rng.random() < 0.35 for table in tables}
    statements = []
    for position, table in enumerate(tables):
        columns, rules, references = [], [], []
        if by_tenant[table]:
            columns += ["tenant_id INTEGER NOT NULL REFERENCES tenants(id)", "id INTEGER NOT NULL"]
            rules.append("PRIMARY KEY (tenant_id, id)")
        else:
            columns.append("id INTEGER PRIMARY KEY")
        for number in range(rng.randint(0, 3)):
            target = rng.randrange(len(tables))
            parent, column = tables[target], f"f{number}"
            # Required only towards earlier tables: a cycle of required references cannot be filled.
            required = " NOT NULL" if target < position and rng.random() < 0.6 else ""
            if by_tenant[parent] and by_tenant[table]:
                columns.append(f"{column} INTEGER{required}")
                rules.append(f"FOREIGN KEY (tenant_id, {column}) REFERENCES {parent}(tenant_id, id)")
            elif by_tenant[parent]:
                columns += [f"{column}_t INTEGER{required}", f"{column} INTEGER{required}"]
                rules.append(f"FOREIGN KEY ({column}_t, {column}) REFERENCES {parent}(tenant_id, id)")
            else:
                columns.append(f"{column} INTEGER{required} REFERENCES {parent}(id)")
            references.append(column)
            if rng.random() < 0.15:
                rules.append(f"UNIQUE ({column})")
        columns += [f"email VARCHAR(20) NOT NULL{' UNIQUE' if rng.random() < 0.3 else ''}", "status TEXT NOT NULL"]
        if references and rng.random() < 0.3:
            rules.append(f"UNIQUE ({references[0]}, status)")
        if len(references) > 1 and rng.random() < 0.3:
            rules.append(f"UNIQUE ({references[0]}, {references[1]})")
        statements.append(f"CREATE TABLE {table} ({', '.join(columns + rules)});")
    rng.shuffle(statements)
    return "\n".join(["CREATE TABLE tenants (id INTEGER PRIMARY KEY);", *statements])


@pytest.mark.parametrize("seed", range(FIRST, FIRST + SCHEMAS))
def test_rows_are_accepted(seed, tmp_path):
    ddl = random_ddl(seed)
    path = tmp_path / "random.db"
    conn = sqlite3.connect(path)
    conn.executescript(ddl)
    schema = asyncio.run(SchemaAnalyzer().analyze_production_schema(connection_string_for(path)))
    code = GeneratorFactory().create_generators_from_schema(schema).generators
    counts = ConfigurationBuilder().create_scenario_templates(schema)["small_store"].entities

    data, failures, _ = run_generators(schema, code, counts, seed=seed)
    assert failures == {}, ddl
    assert check_constraints(schema, data).violations == [], ddl

    conn.execute("PRAGMA foreign_keys = ON")
    for table in GeneratorFactory.sort_by_dependencies(schema.tables, schema.relationships):
        for row in data[table.name]:
            conn.execute(
                f"INSERT INTO {table.name} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    conn.close()
