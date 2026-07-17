# Test Data Workbench

[![CI](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/VolanticSystems/test-data-workbench/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-Apache--2.0-green)
![Tests](https://img.shields.io/badge/tests-303%20passing-brightgreen)

Point it at a database. Get realistic, relationally intact test data back.

Test Data Workbench reflects an unknown schema, classifies what each table represents, and emits working Python generators for it: dependency-ordered, referentially consistent, and readable. The output is not a black box; it is plain generator code you can read, edit, and commit.

<p align="center"><img src="docs/assets/tdw-demo.svg" alt="tdw demo: schema analysis and generator deployment against a SQLite database"></p>

## Quickstart

```bash
pipx install git+https://github.com/VolanticSystems/test-data-workbench.git

# Zero-setup demo: builds a small SQLite shop database and runs the full flow
tdw demo --seed 42

# Or against your own database
tdw analyze "sqlite:///shop.db"
tdw deploy "sqlite:///shop.db" --output ./generated --seed 42
```

`tdw deploy` produces a complete working set in well under a second for typical schemas:

```text
generated/
├── generators/          # One runnable Python generator per table
├── scenarios/           # Volume presets (small_store, growing_business, enterprise, testing)
├── config.yaml          # Regeneration config
└── CONTRIBUTING.md      # How to extend the generated code
```

## Design

Three decisions shape the system:

**Generated code is the product.** Instead of generating rows behind an API, the Workbench generates *generator source code* from your schema. You can diff it, extend it, and check it into your repo. When the tool is wrong about a column, you fix one obvious line, not a configuration DSL.

**Degrade, never fail.** Every generation path has a four-level fallback ladder (specialized → generic → simple → minimal). An unrecognized table gets a plainer generator, not a stack trace. Failures are isolated per table and reported, not cascaded.

**Determinism on demand.** `--seed` makes any run exactly reproducible: same seed, same schema, byte-identical artifacts and identical generated records. CI fixtures stay stable across machines and runs.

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
        DM[Defensive Manager]
        TG[Template Generator]
        V[Validators]
    end
    CLI --> SA
    CLI --> RD
    API --> RD
    SA --> GF
    GF --> CB
    RD --> SA
    DM --> GF
    TG --> CB
    V --> DM
```

- **Schema Analyzer** reflects tables, columns, keys, and foreign-key relationships via SQLAlchemy, then classifies each table's entity type with scored name heuristics.
- **Generator Factory** turns the analysis into per-table generator classes, topologically sorted so parents generate before children (with cycle detection; a cyclic schema degrades gracefully instead of hanging).
- **Defensive Manager** owns the fallback ladder and per-generator error isolation.
- **Validators** gate generated and contributed code: AST-level syntax checks, import safety, required-method presence.

## Data access and privacy

Analysis is metadata-first: structure comes from schema reflection, not your rows. For pattern detection (value ranges, email-shaped columns) the analyzer samples a bounded number of rows per table (`LIMIT 100`). A strict metadata-only mode, which never issues a single SELECT against row data, is the top item on the roadmap. Until it lands, do not point the analyzer at data you are not allowed to read.

## Scope, deliberately

**This is:** a schema-adaptive generator of realistic relational test data, with reproducible output and generated code you own.

**This is not:** ML-based statistical synthesis, production-data masking, or an ETL pipeline. Those are different products with different risk profiles. This tool stays small enough that what it claims, it does every time.

Known limits, stated plainly:

- Entity classification is heuristic. Unrecognized tables still generate, just more plainly (see fallback ladder).
- Type fidelity for loosely typed columns is a work in progress (a `TEXT` column holding timestamps generates text, not dates); generated code is deliberately easy to correct by hand.
- SQLite and PostgreSQL are the supported targets today. MySQL is roadmap.

## Quality

- 303 tests, run on every push across Python 3.10, 3.11, and 3.12, on Linux and Windows.
- Coverage includes execution-level tests of the generated code itself, not just compilation: every template type is generated, executed, and checked for shape, nullability, and seed determinism.
- The suite encodes real found-the-hard-way regressions: cycle detection in dependency sorting, fallback-ladder observability, Windows tempfile semantics.

## Roadmap

1. Strict metadata-only analysis mode (privacy guarantee by construction)
2. PII column flagging in analysis reports
3. Constraint fidelity: unique/composite keys, checks, tighter type mapping
4. Streaming generation for large volumes, flat memory
5. MySQL support; Parquet output
6. Full documentation site (architecture theory, technology deep-dives)
7. PyPI release (until then, install from this repo as above)

## History

Test Data Workbench is the third generation of a test-data tooling lineage; the first two generations were fixed-schema systems, and this one inverted the design to adapt to any schema it meets. It was built AI-accelerated with human-owned architecture; the original build prompt that seeded the system is preserved in [docs/history/](docs/history/).

## License

Apache-2.0. Copyright Volantic Systems.
