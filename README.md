# Test Data Workbench

[![CI](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml)
[![Docs](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/docs.yml/badge.svg)](https://volanticsystems.github.io/test-data-workbench/)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-Apache--2.0-green)
![Tests](https://img.shields.io/badge/tests-575%20passing-brightgreen)

Point it at a database. Get realistic, relationally intact test data back.

Test Data Workbench reflects an unknown schema, classifies what each table represents, and writes Python generators for it. Run them together and you get linked rows that the database accepts: types, lengths, unique keys and foreign keys are respected. The output is not a black box; it is plain generator code you can read, edit, and commit.

<p align="center"><img src="https://raw.githubusercontent.com/VolanticSystems/test-data-workbench/main/docs/assets/tdw-demo.svg" alt="tdw demo: schema analysis, PII flagging, and generator deployment against a SQLite database"></p>

**Documentation:** https://volanticsystems.github.io/test-data-workbench/

## Quickstart

```bash
pipx install test-data-workbench

# Zero-setup demo: builds a small SQLite shop database and runs the full flow
tdw demo --seed 42

# Or against your own database
tdw analyze "sqlite:///shop.db"
tdw deploy "sqlite:///shop.db" --output ./generated

# Then generate linked data for every table, as JSON, CSV or SQL
pip install faker pyyaml
python generated/generate.py --scenario testing --format sql --seed 42

# PostgreSQL needs its driver: pipx install "test-data-workbench[postgres]"
# Read structure only, never touch row data
tdw analyze "postgresql://user:pass@host/db" --metadata-only
```

`tdw deploy` writes a complete working set. The five-table demo schema takes well under a second. The main files:

```text
generated/
├── generate.py          # Runs all generators for a scenario, parents first
├── generators/          # One runnable Python generator per table
├── scenarios/           # Row counts at four sizes; edit them freely
├── config.yaml          # Summary of the analyzed structure
└── README.md            # How to use what was generated
```

## Design

Three decisions shape the system:

**Generated code is the product.** The Workbench can return rows, but its main output is *generator source code* from your schema. You can diff it, extend it, and check it into your repo. When the tool is wrong about a column, you fix one obvious line, not a configuration DSL.

**Degrade, never fail.** A column gets a value suited to its meaning where the name gives one away, and otherwise a plain value of its declared type. A type the tool does not know is named in the deploy notes. Failures are isolated per table and reported, not cascaded. A database that cannot be read is an error: `tdw` says why, exits with a failure code and writes nothing.

**Determinism on demand.** The same seed gives the same rows, on any day and on Windows or Linux, as long as the version of Faker stays the same.

The reasoning behind each is written up in the [documentation](https://volanticsystems.github.io/test-data-workbench/).

## Architecture

```mermaid
graph TB
    subgraph "Interface"
        CLI[tdw CLI]
        API[FastAPI REST API]
    end
    subgraph "Adaptation Engine"
        SA[Schema Analyzer]
        GF[Generator Factory]
        CB[Config Builder]
        RD[Rapid Deployment]
    end
    subgraph "Safety"
        CC[Constraint Check]
        TG[Template Generator]
        V[Validators]
    end
    CLI --> SA
    CLI --> RD
    API --> RD
    SA --> GF
    GF --> CB
    RD --> SA
    CC --> GF
    RD --> CC
    RD --> TG
    CLI --> V
```

- **Schema Analyzer** reflects tables, columns, keys, and foreign-key relationships via SQLAlchemy, then classifies each table's entity type with scored name heuristics.
- **Generator Factory** turns the analysis into per-table generator classes, and orders them so that parents come before the tables that refer to them.
- **Constraint Check** runs every generator once and checks the rows against the schema.
- **Validators** check the structure of a generator without running it.

The constraint check covers primary and unique keys, required columns, foreign keys, text lengths and allowed values. Deploy prints what it finds, by table and column, and exits with code 3 if some rows would be refused.

## Data access and privacy

Analysis is metadata-first: structure comes from schema reflection, not your rows. By default the analyzer also counts rows, and reads up to 100 rows from each of the first five tables to describe patterns on screen. Nothing derived from row contents is written to the generated files.

Pass `--metadata-only` and the analyzer issues **zero SQL statements that read table data**: no `SELECT`, no `COUNT`, no sampling. It works from reflected structure alone. This is verified by a test that captures every executed statement and asserts none read a user table. Use it when you may see a schema's shape but not its contents.

The analyzer also flags columns likely to hold personal data (email, name, address, and similar) from their names, so a schema review surfaces them. Because it is name-based, it works in metadata-only mode too. It is a checklist aid, not an authority.

## Security

Generated code is built from database names, so those names are treated as untrusted: they reach the code only as escaped strings. `tdw validate` reads a file and does not run it unless you add `--run`; it finds mistakes, and is not a security review.

The REST API has no authentication. It is meant for the machine it runs on, and answers only requests addressed to that machine.

## Scope, deliberately

**This is:** a schema-adaptive generator of realistic relational test data, with reproducible output and generated code you own.

**This is not:** ML-based statistical synthesis, production-data masking, or an ETL pipeline. Those are different products with different risk profiles. Keeping the scope narrow is deliberate.

Known limits, stated plainly:

- Entity classification is heuristic. Unrecognized tables still generate, just more plainly (see the fallback ladder).
- Columns whose name signals a date or timestamp are generated as dates even when loosely typed; a loosely typed column with a non-obvious name is generated as text, and generated code is deliberately easy to correct by hand.
- `CHECK` constraints are not taken into account. Deploy says which tables have them.
- Partition bounds, exclusion constraints, triggers and rules on domains are not taken into account either. Deploy names the first two and the last where it finds them.
- One database schema at a time (`--schema`). Tables that refer to each other in a cycle through required columns cannot be filled.
- The data is meant for empty tables: keys count from 1, and would collide with rows that are already there.
- SQLite and PostgreSQL are the supported targets today. MySQL is roadmap.

## Quality

- 575 tests, run on every push across Python 3.10, 3.11, and 3.12, on Linux and Windows, plus a PostgreSQL integration job against a real database.
- Coverage includes execution-level tests of the generated code itself, not just compilation. The rows are inserted into real SQLite and PostgreSQL databases with every constraint enforced. That includes randomly made schemas with cycles, shared tenant keys and overlapping unique keys.
- The suite encodes real found-the-hard-way regressions: hostile table and column names, unreachable databases, composite and self-referencing keys, and output that differs between systems.

## Roadmap

1. `CHECK` constraints
2. Streaming generation for large volumes, flat memory
3. MySQL support; Parquet output

## History

Test Data Workbench is the third generation of a test-data tooling lineage; the first two generations were fixed-schema systems, and this one inverted the design to adapt to any schema it meets. It was built AI-accelerated with human-owned architecture; the original build prompt that seeded the system is preserved in [docs/history/](docs/history/), and the full story is in the [documentation](https://volanticsystems.github.io/test-data-workbench/).

## License

Apache-2.0. Copyright Volantic Systems.
