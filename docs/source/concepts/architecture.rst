============
Architecture
============

Test Data Workbench is a pipeline: a schema goes in one end, a directory of
generator code comes out the other. The stages are separable and each has a
single responsibility.

The pipeline
============

.. mermaid::

   graph TB
       subgraph Interface
           CLI[tdw CLI]
           API[FastAPI REST API]
       end
       subgraph "Adaptation Engine"
           SA[Schema Analyzer]
           GF[Generator Factory]
           CB[Config Builder]
           RD[Rapid Deployment]
       end
       subgraph Safety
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

Stages
======

Schema Analyzer
---------------

The entry point. Given a SQLAlchemy connection string, it reflects the database
structure through SQLAlchemy's ``Inspector``: tables, columns with their types,
lengths, precision and allowed values, primary keys, unique constraints and
foreign keys. Composite keys are kept whole. It also reads unique indexes, leaves
out partitions and SQLite virtual tables, and notes rules that generated rows may
break, such as exclusion constraints. On top of that structure it adds:

- **Entity classification.** Each table is scored against name patterns to
  assign an entity type (user, product, order, and so on). The scoring is
  heuristic and deliberately transparent; its limits are documented in
  :doc:`schema-adaptation`.
- **Personal data flags**, from column names alone.
- **Patterns in sampled rows**, such as a column that holds email addresses.
  These are shown on screen and do not influence the generated code.

Structural analysis never reads row data. Counting and sampling rows do, and
can be switched off entirely; see :doc:`privacy`.

A table that cannot be read is left out and named in the output. A database
that cannot be read, or that has no tables, is an error.

Generator Factory
-----------------

Turns the analysis into code. Every table goes through the same template and
gets one module with one generator class. Which parts of the template appear
depends on the table: bookkeeping for unique columns, references to parent
rows, references to earlier rows of the same table.

Two modules do the deciding. ``core/values.py`` chooses the Python expression
for each column, as described in :doc:`fallback-ladder`. ``core/identifiers.py``
turns table names into safe file, module and class names. Database names are
untrusted input: they reach the generated code only as escaped strings, or as
names made by that module.

Tables are ordered by a topological sort of the foreign-key graph, so that a
table's parents come before it. A cycle has no such order. The sort breaks it at
a reference that may be null, if there is one, and ends instead of looping
forever.

Constraint Check
----------------

Runs every generator once, in memory, with the row counts of the ``small_store``
scenario, and checks the rows against the schema: primary keys and unique
constraints (composite ones too, and without regard to case),
required columns, foreign keys, basic types, text lengths, numeric precision and
allowed values. It prints a summary line, such as ``Constraint check: 57 checks
passed``, and below it what is wrong, by table and column.

``CHECK`` constraints, triggers and anything else that only the database can
judge are not checked. Deploy names the tables that have ``CHECK`` constraints.

The check reports; it does not block. A deploy with violations still writes its
files, lists every problem, and exits with code 2.

Template Generator and Config Builder
-------------------------------------

The Template Generator writes what goes with the generators: ``generate.py``,
which runs them all for a scenario, the ``README.md`` and ``CONTRIBUTING.md``,
and three starting points for writing a generator by hand, in
``generators/templates/``.

The Config Builder writes ``config.yaml``, a summary of the analyzed structure,
and the scenarios: row counts per table at four sizes (testing, small store,
growing business, enterprise), each capped by what the table's unique keys can
hold.

Validators
----------

Used by ``tdw validate`` and by the API to check a hand-edited generator or
scenario. Generator code is parsed, not run: valid syntax, the required class
and methods, and none of a short list of blocked imports and calls. This finds
mistakes. It is not a security review of code from someone you do not trust.

Rapid Deployment
----------------

The orchestrator behind ``tdw deploy``. It runs the stages above in order,
records the time each phase takes, and writes the output directory. It writes
all files or, if any of them already exists and ``--force`` was not given, none.

Interfaces
==========

The same engine is reachable two ways:

- **CLI** (``tdw``): the primary interface, documented in :doc:`../reference/cli`.
- **FastAPI REST API**: the same operations over HTTP with automatic OpenAPI
  documentation. It has no authentication and is meant for the machine it runs
  on; see :doc:`../technologies/fastapi`.

Package layout
==============

.. code-block:: text

   src/test_data_workbench/
   ├── core/           # models, values, naming and identifiers, templates,
   │                   # validators, feature flags, defensive manager
   ├── adaptation/     # schema analyzer, generator factory, constraint check,
   │                   # config builder, rapid deployment
   ├── api/            # FastAPI app and endpoints
   └── cli/            # tdw entry point, one module per subcommand

``core/defensive_manager.py`` is a library class for running generator classes
of your own with fallbacks. The pipeline does not use it. Only the API creates
one, to fill in its health endpoint.
