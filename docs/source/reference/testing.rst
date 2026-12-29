===================
Testing and Quality
===================

The test suite is treated as part of the product, not an afterthought. This
page describes what it covers and the philosophy behind how it is structured.

Scope
=====

The suite has 501 tests in 20 modules. It runs on every push across Python 3.10,
3.11, and 3.12, on both Linux and Windows, plus a coverage job and a job that
runs the PostgreSQL tests against a real server. It covers the analyzer, the
generator factory and the values it chooses, the constraint check, the
validators, the configuration and template layers, the defensive manager, the
API endpoints, and the CLI.

Rows that a database accepts
============================

The central promise is that generated rows go into the database they were made
for, so that is what ``tests/test_insertable.py`` tests. Each case creates real
tables, runs ``tdw deploy``, runs the generated ``generate.py`` as a user would,
and loads the resulting SQL into the same database with all constraints on.

The cases are schema shapes that have caused trouble: junction tables with a
composite key, tables that refer to themselves, one-to-one relations, keys to a
unique column, very short text columns, names with spaces, quotes and non-Latin
characters, cycles, composite keys that share columns, unique indexes, and some
thirty PostgreSQL types. Some cases load a large scenario. They run on SQLite
everywhere, and on PostgreSQL where a server is configured.

Execution-level testing of generated code
=========================================

The same idea applies to smaller tests: the generated code is tested by
*running* it, not merely by compiling it.

This distinction is not academic. An earlier version of the suite checked that
generated generators parsed and compiled, and they did, while several of them
raised ``NameError`` the moment they were actually executed. Compilation is not
execution; syntactically valid code can still be wrong. The suite executes the
code and asserts on the records it produces: correct count, correct shape,
populated non-nullable columns, and identical output under a fixed seed.

Untrusted names
===============

Generated code is built from table and column names, which can contain anything.
``tests/test_hostile_input.py`` deploys a database whose names try to run code,
change SQL and write files outside the output directory, and checks that none of
it happens. The same module covers passwords in error messages, the limits of
the API, and that ``tdw validate`` runs nothing unless asked.

Regressions are encoded, not just fixed
=======================================

Several tests exist because of specific bugs found the hard way. Each is kept so
the same mistake cannot return quietly:

- **Cycles** in dependency sorting: a cyclic foreign-key graph must end in a
  defined order, not loop forever, and a long chain must not exhaust the stack.
- **Problems are reported**: a table whose generator cannot produce rows, or
  that could not be read, must be named in the output.
- **Unreachable databases**: a failed connection is an error that writes
  nothing, not a reason to generate made-up data.
- **Output that differs between systems**: one test compares seeded values with
  fixed expectations, and another moves the clock by more than a year.

Determinism as a tested property
================================

Reproducibility is verified, not assumed. Tests confirm that two deploys write
byte-identical files and that a seeded generator produces identical records. See
:doc:`../concepts/design-principles`.

Running the suite
=================

.. code-block:: bash

   pip install -e ".[dev]"
   pytest

The PostgreSQL tests are skipped unless ``TDW_TEST_POSTGRES_URL`` is set. To run
them, install the extra, start the server from ``docker-compose.yml``, and set
the variable as described at the top of ``tests/test_postgres_integration.py``.
