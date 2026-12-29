==========
Quickstart
==========

This walks through the whole flow in a few minutes, starting from nothing.

The zero-setup path
===================

If you just want to see it work, ``tdw demo`` needs no database of your own:

.. code-block:: bash

   tdw demo --seed 42

It builds a small SQLite e-commerce database (users, categories, products,
orders, order items), analyzes it, and deploys a generator set against it. The
database is ``tdw-demo/demo.db`` and the generators are in
``tdw-demo/generated/``. The ``--seed`` makes the contents of the database
reproducible.

Existing files are not overwritten. To run the demo again, add ``--force`` or
choose another directory with ``--output``.

Against your own database
=========================

Point ``analyze`` at any SQLAlchemy connection string to see what the tool makes
of your schema. If you have no database at hand, use the one from the demo,
``sqlite:///tdw-demo/demo.db``.

.. code-block:: bash

   tdw analyze "sqlite:///shop.db"
   tdw analyze "postgresql://user:pass@host:5432/shop"

The report lists tables with their inferred entity types, relationships,
patterns found in a small sample of rows, and any columns flagged as potential
PII. To read only structure and never touch row data, add ``--metadata-only``
(see :doc:`../concepts/privacy`). In PostgreSQL, ``--schema NAME`` reads a schema
other than the default one.

Generate the generators
=======================

``deploy`` runs the full pipeline and writes an output tree:

.. code-block:: bash

   tdw deploy "sqlite:///shop.db" --output ./generated

The result:

.. code-block:: text

   generated/
   ├── generate.py          # runs all generators for a scenario
   ├── generators/          # one runnable generator per table
   │   └── templates/       # starting points for writing your own
   ├── scenarios/           # row counts at four sizes
   ├── config.yaml          # summary of the analyzed structure
   ├── README.md            # how to use what was generated
   └── CONTRIBUTING.md      # how to change or add a generator

Deploy runs each generator once and prints whether the rows satisfy the schema.
Read what it lists under *Needs attention* and *Notes*, if anything. It exits
with 2 if the files were written but some rows would be refused.

Generate linked data
====================

``generate.py`` runs all generators, parents first, so that every foreign key
refers to a row that exists:

.. code-block:: bash

   python generated/generate.py --scenario testing --format sql --seed 42

It writes one file per table to ``generated/data/sql/`` (``data/<format>/`` in
general), numbered so that loading them in name order loads parents first. Load
them into empty tables: keys count from 1. The format is ``json`` (the default),
``csv`` or ``sql``. The same seed gives the same data. The scenarios are
``testing``, ``small_store``, ``growing_business`` and ``enterprise``; edit the
row counts in ``scenarios/`` freely. Data files from an earlier run are replaced.

.. note::

   ``generate.py`` is a separate program that needs Faker and PyYAML. If you
   installed the tool with ``pipx``, your own Python does not have them yet:

   .. code-block:: bash

      pip install faker pyyaml

Use one generator
=================

The generators are ordinary Python. From the directory that contains
``generated/``, import one and call it:

.. code-block:: python

   from generated.generators.users import UsersGenerator

   gen = UsersGenerator(seed=42)
   for row in gen.generate(5):
       print(row)

Because the seed is fixed, this prints the same five rows every time. Remove the
seed for fresh data on each run.

On its own, a table with foreign keys gets placeholder values in them. To link
it, pass rows of the tables it refers to:

.. code-block:: python

   from generated.generators.orders import OrdersGenerator
   from generated.generators.users import UsersGenerator

   users = UsersGenerator(seed=42).generate(10)
   orders = OrdersGenerator(reference_data={"users": users}, seed=42).generate(30)

After editing a generator, check it:

.. code-block:: bash

   tdw validate generated/generators/users.py --run

Without ``--run`` the file is only read, not executed.

Next steps
==========

- Understand the output: :doc:`../concepts/design-principles`
- See how classification works and where it is fallible:
  :doc:`../concepts/schema-adaptation`
- Full command reference: :doc:`../reference/cli`
