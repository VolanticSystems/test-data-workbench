# Test Data Workbench

[![CI](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml)
[![Docs](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/docs.yml/badge.svg)](https://volanticsystems.github.io/test-data-workbench/)
[![PyPI](https://img.shields.io/pypi/v/test-data-workbench)](https://pypi.org/project/test-data-workbench/)
![Python](https://img.shields.io/pypi/pyversions/test-data-workbench)
![License](https://img.shields.io/badge/license-Apache--2.0-green)

**Realistic, relationally consistent test data for any SQLite or PostgreSQL database, generated from the schema you already have.**

Point Test Data Workbench at a database. It reads the schema, works out what each table and column holds, and writes a Python generator for every table. Run the generators and you get linked rows that the database accepts: types, lengths, unique keys and foreign keys are respected, and every order belongs to a customer that exists.

There is no configuration to write and no model to train. The result is ordinary Python that you can read, edit and commit next to your tests.

<p align="center"><img src="https://raw.githubusercontent.com/VolanticSystems/test-data-workbench/main/docs/assets/tdw-demo.svg" alt="tdw demo: schema analysis, PII flagging, and generator deployment against a SQLite database"></p>

## Why use it

- **It starts from the schema, not from a configuration file.** The database already describes its tables, types and relationships. The Workbench reads that description, so there is nothing to write first and nothing to keep in step afterwards.
- **The data loads.** Rows are generated parents first, and foreign keys are taken from rows that exist. Composite keys, self-references, one-to-one relations and unique constraints are handled. The test suite proves it by inserting generated rows into real SQLite and PostgreSQL databases with every constraint enforced.
- **You own the output.** The product is generator source code, one readable class per table. When a guess about a column is wrong, you change one line of Python.
- **Runs are repeatable.** The same seed gives the same rows, on any day and on Windows or Linux, so a fixture that fails in CI fails the same way on your machine.
- **It respects your data.** No existing row is ever copied into the output. With `--metadata-only`, the tool reads structure alone and never queries the contents of a table.
- **It tells you what it could not do.** After generating, it checks the rows against the schema and reports, by table and column, anything the database would refuse.

## Quick start

```bash
pipx install test-data-workbench

# See it work, with no database of your own:
# builds a small SQLite shop database and runs the whole flow against it
tdw demo --seed 42
```

Against your own database:

```bash
# 1. See what the tool makes of the schema
tdw analyze "sqlite:///shop.db"

# 2. Write a generator for every table
tdw deploy "sqlite:///shop.db" --output ./generated

# 3. Generate linked data for all tables, as JSON, CSV or SQL
pip install faker pyyaml
python generated/generate.py --scenario testing --format sql --seed 42
```

For PostgreSQL, install the driver with the tool and pass a PostgreSQL URL:

```bash
pipx install "test-data-workbench[postgres]"
tdw analyze "postgresql://user:password@host/dbname" --metadata-only
```

## What you get

`tdw deploy` writes a self-contained directory:

```text
generated/
├── generate.py          # Runs all generators for a scenario, parents first
├── generators/          # One runnable Python generator per table
├── scenarios/           # Row counts at four sizes; edit them freely
├── config.yaml          # Summary of the analyzed structure
└── README.md            # How to use what was generated
```

Each generator is plain Python. This is the part of the generated `orders.py` that builds a row for the demo database; `user_id` is taken from a user that was generated before it:

```python
def _row(self, number: int) -> Dict[str, Any]:
    parent_1 = self._parent('users', 'id')
    row = {
        'id': number,
        'user_id': parent_1['id'] if parent_1 else self.rng.randint(1, 1000),
        'total': round(self.rng.uniform(0, 1000), 2),
        'status': self.rng.choice(('pending', 'active', 'completed', 'cancelled')),
        'created_at': self._datetime().isoformat(sep=' '),
    }
    return row
```

And this is what `generate.py --format sql --seed 42` writes for the same database, one file per table, numbered in loading order:

```sql
INSERT INTO "users" ("id", "username", "email", "first_name", "last_name", "created_at") VALUES (1, 'jeffrey40', 'singletonvanessa@example.net', 'Jesse', 'Lee', '2024-08-27 12:36:51');
INSERT INTO "orders" ("id", "user_id", "total", "status", "created_at") VALUES (1, 9, 339.26, 'pending', '2022-12-20 13:49:56');
INSERT INTO "order_items" ("id", "order_id", "product_id", "quantity", "unit_price") VALUES (1, 12, 24, 1, 176.86);
```

## How it works

1. **Analyze.** The tool reads the database catalog through SQLAlchemy: tables, columns, types, keys, unique constraints and foreign keys. It also flags columns that are likely to hold personal data, by name.
2. **Choose values.** The declared type of a column decides what is valid. The column name decides what is plausible within that: `email` gets an email address, `created_at` a timestamp, `country CHAR(2)` a country code. A column whose name says nothing gets a plain value of its type.
3. **Write generators.** One class per table, ordered so that parents come before the tables that refer to them.
4. **Check.** Every generator is run once and its rows are checked against the schema: primary and unique keys, required columns, foreign keys, text lengths and allowed values. `tdw deploy` prints what it finds and exits with code 3 if some rows would be refused.

The same engine is available as a local REST API (FastAPI) for integration with other tools. The [documentation](https://volanticsystems.github.io/test-data-workbench/) explains the design decisions and the architecture in detail.

## Data access and privacy

The tool is clear about what it reads.

- **Structure** always comes from the database catalog, never from your rows.
- **By default** the analyzer also counts rows, and reads up to 100 rows from each of the first five tables to describe patterns on screen. Nothing derived from row contents is written to the generated files.
- **With `--metadata-only`** it issues no SQL statement that reads table data: no `SELECT`, no `COUNT`, no sampling. A test captures every statement executed in this mode and asserts that none reads a user table. Use it when you may see the shape of a database but not its contents.

Columns that are likely to hold personal data (email, name, address and similar) are flagged from their names, so that a schema review brings them up. This works in metadata-only mode as well. It is an aid for review, not a classification with authority.

## Security

- **Database names are treated as untrusted input.** Generated code is built from table and column names, so those names reach the code only as escaped strings, and file names are derived from a safe form of them.
- **`tdw validate` does not run the file it checks** unless you add `--run`. It finds structural mistakes; it is not a security review of untrusted code.
- **The REST API has no authentication.** It is intended for the machine it runs on, and answers only requests addressed to that machine.
- **Passwords in connection strings** are kept out of error messages, API responses and logs.

## Scope and limits

Test Data Workbench generates structurally valid, plausible relational test data. It is not statistical or machine-learning synthesis, it does not mask or anonymize production data, and it is not an ETL tool. Those are different products with different risk profiles.

Limits worth knowing before you start:

- Reading meaning from names is a heuristic. A column with an unhelpful name gets a plain value of its declared type, which is why the output is code that is easy to correct.
- `CHECK` constraints, exclusion constraints, partition bounds, triggers and rules on PostgreSQL domains are not followed. `tdw deploy` names the tables where it finds them, triggers excepted.
- Tables that all require each other in a cycle cannot be filled. A cycle with at least one optional reference can.
- One database schema is read at a time (`--schema`).
- The data is meant for empty tables. Keys count from 1 and would collide with rows that are already there.
- SQLite and PostgreSQL are supported today.

The [scope page](https://volanticsystems.github.io/test-data-workbench/introduction/scope.html) of the documentation covers these in full.

## Tested

- More than 500 automated tests run on every push, on Linux and Windows, with Python 3.10, 3.11 and 3.12, including a job against a real PostgreSQL server.
- Generated code is tested by running it. The resulting rows are inserted into real SQLite and PostgreSQL databases with every constraint enforced.
- The suite covers hostile table and column names, unreachable databases, composite and self-referencing keys, tables that share a tenant key, and randomly generated schemas.

## Documentation

The full documentation is at **https://volanticsystems.github.io/test-data-workbench/**. It covers installation, a quick start, the design principles, the architecture, the command and API reference, and a chapter on each library the tool is built on.

## Roadmap

1. `CHECK` constraints
2. Streaming generation for large volumes with constant memory use
3. MySQL support and Parquet output

## About

Test Data Workbench is developed by Volantic Systems. It is the third generation of a test data tool: the first two were built around a fixed schema, and this one reverses that design to adapt to any schema it is given. It was built with AI assistance under human-owned architecture; the specification that started this generation is kept in [docs/history/](docs/history/).

## License

Apache-2.0. Copyright Volantic Systems.
