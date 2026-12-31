# Test Data Workbench

[![CI](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml)
[![Docs](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/docs.yml/badge.svg)](https://volanticsystems.github.io/test-data-workbench/)
[![PyPI](https://img.shields.io/pypi/v/test-data-workbench)](https://pypi.org/project/test-data-workbench/)
![Python](https://img.shields.io/pypi/pyversions/test-data-workbench)
![License](https://img.shields.io/badge/license-Apache--2.0-green)

Test Data Workbench fills a SQLite or PostgreSQL database with realistic test data, working from the schema the database already has.

You point it at a database. It reads the tables, columns, keys and constraints, decides what each column should hold, and writes a Python generator for every table. Running the generators gives you rows that the database accepts. An order refers to a customer that exists, an email column holds email addresses, and a `VARCHAR(20)` never gets 21 characters.

You write no configuration file. What you get is ordinary Python, which you can read, change and commit with your tests.

<p align="center"><img src="https://raw.githubusercontent.com/VolanticSystems/test-data-workbench/main/docs/assets/tdw-demo.svg" alt="tdw demo: schema analysis, PII flagging, and generator deployment against a SQLite database"></p>

## Quick start

```bash
pipx install test-data-workbench

# Builds a small SQLite shop database and runs the whole flow against it
tdw demo --seed 42
```

Against your own database:

```bash
# See what the tool makes of the schema
tdw analyze "sqlite:///shop.db"

# Write a generator for every table
tdw deploy "sqlite:///shop.db" --output ./generated

# Generate linked data for all tables, as JSON, CSV or SQL
pip install faker pyyaml
python generated/generate.py --scenario testing --format sql --seed 42
```

PostgreSQL needs its driver, which comes with the `postgres` extra:

```bash
pipx install "test-data-workbench[postgres]"
tdw analyze "postgresql://user:password@host/dbname" --metadata-only
```

## What it writes

`tdw deploy` creates one directory:

```text
generated/
├── generate.py          # Runs all generators for a scenario, parents first
├── generators/          # One runnable Python generator per table
├── scenarios/           # Row counts at four sizes, which you can edit
├── config.yaml          # Summary of the analyzed structure
└── README.md            # How to use what was generated
```

Each generator is a short class. Below is the method that builds a row in the generated `orders.py` for the demo database. The `user_id` comes from a user that was generated earlier.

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

If the tool guessed wrong about a column, you change that one line.

`generate.py --format sql --seed 42` then writes a file per table, numbered in the order to load them. These are the first rows of three of those files:

```sql
INSERT INTO "users" ("id", "username", "email", "first_name", "last_name", "created_at") VALUES (1, 'jeffrey40', 'singletonvanessa@example.net', 'Jesse', 'Lee', '2024-08-27 12:36:51');
INSERT INTO "orders" ("id", "user_id", "total", "status", "created_at") VALUES (1, 9, 339.26, 'pending', '2022-12-20 13:49:56');
INSERT INTO "order_items" ("id", "order_id", "product_id", "quantity", "unit_price") VALUES (1, 12, 24, 1, 176.86);
```

The same seed gives the same rows on any day, on Windows and on Linux, so a test that fails in CI fails the same way on your machine.

## How it decides what to generate

The declared type of a column sets what is valid, and the column name suggests what is plausible within that. A text column called `email` gets an email address and `created_at` gets a timestamp. A `CHAR(2)` column called `country` gets a two-letter country code. When the name says nothing, the column gets a plain value of its type.

Tables are generated parents first, and a foreign key takes its value from a parent row that was already generated. This also works for composite keys, for tables that refer to themselves, and for one-to-one relations. Unique constraints are followed, including those that span several columns.

After writing the generators, `tdw deploy` runs each one and checks the rows against the schema. If the database would refuse some of them, it names the table and column and exits with code 3.

The same engine can be called over HTTP through a local REST API built on FastAPI. The [documentation](https://volanticsystems.github.io/test-data-workbench/) describes the design and the architecture.

## What it reads from your database

The structure always comes from the database catalog.

By default the analyzer also counts the rows of each table, and reads up to 100 rows from each of the first five tables so that it can describe patterns on screen. Nothing taken from row contents ends up in the generated files, and existing rows are never copied into the output.

With `--metadata-only` the tool sends no statement that reads table data. A test records every statement sent in this mode and fails if one of them touches a user table. Use this mode when you are allowed to see how a database is built but not what is in it.

The analyzer flags columns whose names suggest personal data, such as `email` or `address`, so that they come up when someone reviews the schema. The flag is a hint for that review and may be wrong in either direction.

## Security

Generated code is built from table and column names, and a database may come from someone you do not trust. The tool therefore puts names into code only as escaped strings, and derives file names from a restricted form of them.

`tdw validate` checks the structure of a generator file without running it. Add `--run` for code you trust.

The REST API has no authentication and is meant for the machine it runs on. It answers only requests addressed to that machine. Passwords in connection strings are kept out of error messages, API responses and logs.

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Limits

Test Data Workbench generates plausible data that fits the structure of a database. It does not learn the statistics of existing data, and it does not mask or anonymize production data.

- Meaning is read from column names. A column with an uninformative name gets a plain value of its type.
- `CHECK` constraints, exclusion constraints, partition bounds, triggers and rules on PostgreSQL domains are not followed. `tdw deploy` names the tables that have them, except for triggers.
- Tables that all require each other in a cycle cannot be filled. If one reference in the cycle is optional, they can.
- One database schema is read at a time. Choose it with `--schema`.
- The data is meant for empty tables. Keys count from 1 and would collide with existing rows.
- SQLite and PostgreSQL are supported.

The [scope page](https://volanticsystems.github.io/test-data-workbench/introduction/scope.html) of the documentation has the details.

## Testing

More than 500 automated tests run on every change, on Linux and Windows with Python 3.10, 3.11 and 3.12. One job runs against a PostgreSQL server.

The tests run the generated code and insert its rows into SQLite and PostgreSQL with all constraints enforced. They cover table and column names written to cause harm, databases that cannot be reached, composite keys, tables that share a tenant key, and schemas made at random.

## Documentation

https://volanticsystems.github.io/test-data-workbench/ has installation instructions, a walkthrough, the command and API reference, and a chapter on each library the tool uses. Changes between versions are in the [changelog](CHANGELOG.md).

## Roadmap

1. `CHECK` constraints
2. Generation in batches, so that large volumes need little memory
3. MySQL support and Parquet output

## About

Test Data Workbench is developed by Volantic Systems. It was built with AI assistance; the architecture, the design decisions and the review of the result are ours.

## License

Apache-2.0. Copyright Volantic Systems.
