=================
Design Principles
=================

Three decisions shape everything else in Test Data Workbench. They are worth
stating plainly, because they explain not just how the system works but why it
declines to do certain things that competing tools do.

Generated code is the product
=============================

Most synthetic-data tools generate *rows*: you configure them, and they hand
back data, either directly into a database or through an API. The generation
logic stays inside the tool.

Test Data Workbench generates *generator source code* instead. When you run
``tdw deploy`` against a schema, the output is a directory of readable Python
modules, one per table:

.. code-block:: text

   generated/
   ├── generate.py          # runs all generators for a scenario
   ├── generators/
   │   ├── users.py
   │   ├── products.py
   │   ├── orders.py
   │   └── templates/       # starting points for your own
   ├── scenarios/
   ├── config.yaml
   ├── README.md
   └── CONTRIBUTING.md

This is a deliberate trade. It costs a layer of indirection: you run generated
code rather than call a library function. It buys three things that matter more
in practice.

**Inspectability.** You can read exactly how every column is produced. There is
no hidden model, no opaque configuration resolution. What you see in
``users.py`` is what runs.

**Correctability.** When the tool misreads a column, the fix is one obvious line
of Python, not a new entry in a configuration DSL that you must first learn.
Heuristic classification is *always* going to be wrong sometimes; the design
assumption is that being wrong in a way you can trivially fix beats being wrong
in a way you have to work around.

**Ownership.** Generated generators are yours. Commit them, extend them, code-
review them like any other module. The tool can leave your project entirely and
the fixtures keep working.

Degrade, never fail
===================

A schema-adaptive tool meets schemas it does not fully understand. The design
question is what happens then. Test Data Workbench settles it per column, in
the order described in :doc:`fallback-ladder`:

#. **Meaning**, where the column's name gives one away: an email address for
   ``email``, a price for ``price``, always within the declared type.
#. **Type**, where it does not: plain text of the right length, an integer, a
   date.
#. **A placeholder**, where the tool does not know the type either. Deploy names
   those columns.

An unfamiliar table does not break the run; it gets plainer values. Problems are
isolated per table and reported: a generator that cannot produce rows is named,
with the reason, and the others are still written.

The ladder is for schemas the tool can read but does not fully understand. A
database it cannot read at all, or one with no tables, is an error: ``tdw``
says why, exits with a failure code and writes nothing.

The principle behind the principle: **for test data, partial and plausible beats
perfect and fragile.** A dataset that is 90% ideal and 100% present is more
useful than one that is flawless for the tables the tool understood and absent
for the rest.

Determinism on demand
=====================

Reproducibility is not automatic in a system built on ``Faker`` and ``random``.
It has to be engineered, and small leaks defeat it. Test Data Workbench treats
byte-level reproducibility as a testable property, not an aspiration.

There are two outputs to reproduce. The generated *code* depends only on the
schema and the version of the tool, so two deploys of the same database write
identical files:

.. code-block:: bash

   tdw deploy "sqlite:///shop.db" -o out_a
   tdw deploy "sqlite:///shop.db" -o out_b
   diff -r out_a out_b        # no differences

The generated *data* depends on the seed you give ``generate.py`` or a generator
class. The same seed gives the same rows, on any day and on Windows or Linux, as
long as the version of Faker stays the same:

.. code-block:: bash

   python out_a/generate.py --seed 42
   python out_b/generate.py --seed 42
   diff -r out_a/data out_b/data        # no differences

Achieving that meant closing leaks that are easy to miss:

- **Wall-clock values.** Anything derived from today's date makes two runs
  differ. Generated dates fall in fixed years instead, 2020 to 2024 by default.
- **Hash-seeded iteration order.** Python randomizes the iteration order of
  sets of strings between processes. Emitting anything derived from
  ``set(...)`` iteration silently breaks cross-process reproducibility; the
  code sorts before emitting.
- **Shared random state.** Each generator has its own ``random.Random`` and its
  own seeded Faker, so what one generator does cannot change another's values.

This is what makes the output safe to use as CI fixtures, where a
nondeterministic dataset is worse than none.

What these principles rule out
==============================

Stating the principles also settles what the tool does *not* try to be, covered
in :doc:`privacy` and :doc:`../introduction/scope`:

- It is not a statistical or ML synthesizer. It does not learn distributions
  from your data; it produces plausible values from schema structure.
- It is not a production-data masking tool. Preserving the statistical shape of
  real rows is a different problem with a different risk profile.
- It is not an ETL or data-pipeline framework.

Those are real, valuable products. Keeping them out of scope is what lets this
tool make its own guarantees hold every time.
