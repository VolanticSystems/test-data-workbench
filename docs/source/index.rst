Test Data Workbench
===================

Point it at a database. Get realistic, relationally intact test data back.

Test Data Workbench connects to a database, reads its schema, works out what
each table and column represents, and writes Python generators that produce
plausible data for it. The generators come out as readable source you can edit
and commit. Run together, they produce linked rows that respect the types,
lengths, unique keys and foreign keys of the database.

By default the analysis also counts rows, and reads up to 100 rows from each of
the first five tables to describe patterns such as email addresses on screen.
With ``--metadata-only`` it reads the structure alone and never queries the
contents of a table.

It supports SQLite and PostgreSQL, installs as a single command-line tool, and
takes about a minute to try.

Try it
------

.. code-block:: bash

   pipx install test-data-workbench

   # Zero-setup: build a small SQLite shop database and run the full flow
   tdw demo --seed 42

   # Or against your own database
   tdw analyze "sqlite:///shop.db"
   tdw deploy  "sqlite:///shop.db" --output ./generated

   # Then generate linked data for every table, as JSON, CSV or SQL
   pip install faker pyyaml
   python generated/generate.py --scenario testing --format sql --seed 42

:doc:`getting-started/installation` covers the other install methods and the
PostgreSQL extra.

Where to go from here
---------------------

Every page stands on its own, so start wherever your question is.

**Deciding whether this is the right tool.** :doc:`introduction/the-problem`
explains why test data is harder than it looks and how the usual approaches
fail. :doc:`introduction/the-approach` explains what this tool does instead and
why it emits code rather than rows. :doc:`introduction/scope` is the honest
boundary: who it is for, when it is the wrong choice, and what it will never do.

**Getting it running.** :doc:`getting-started/installation` and
:doc:`getting-started/quickstart`.

**Understanding how it works.** :doc:`concepts/architecture` follows the
pipeline end to end. :doc:`concepts/schema-adaptation` covers how an unknown
schema is classified, :doc:`concepts/fallback-ladder` covers how a value is
chosen when a name or type says little, and :doc:`concepts/privacy` covers the
data-access guarantees and their limits.

**Looking up a specific technology.** :doc:`technologies/index` is a menu of
the whole stack, one page each, covering what the library does here, the idea
underneath it, the sharp edges, and verified links for going deeper.

**Command and API details.** :doc:`reference/cli`, :doc:`reference/api`, and
:doc:`reference/testing`.

.. note::

   These docs describe the system as it actually behaves. Where a capability
   is deliberately out of scope, or an implementation has a limit worth
   knowing, the relevant page says so rather than leaving it to be discovered.

.. toctree::
   :maxdepth: 2
   :caption: Introduction

   introduction/the-problem
   introduction/the-approach
   introduction/scope

.. toctree::
   :maxdepth: 2
   :caption: Getting Started

   getting-started/installation
   getting-started/quickstart

.. toctree::
   :maxdepth: 2
   :caption: Concepts

   concepts/design-principles
   concepts/architecture
   concepts/schema-adaptation
   concepts/fallback-ladder
   concepts/privacy

.. toctree::
   :maxdepth: 2
   :caption: Foundations

   foundations/test-data-principles
   foundations/lineage

.. toctree::
   :maxdepth: 2
   :caption: Technology Stack

   technologies/index
   technologies/python
   technologies/packaging
   technologies/sqlalchemy
   technologies/pandas
   technologies/faker
   technologies/jinja2
   technologies/rich
   technologies/fastapi
   technologies/uvicorn
   technologies/pydantic
   technologies/pyyaml
   technologies/pytest

.. toctree::
   :maxdepth: 2
   :caption: Reference

   reference/cli
   reference/api
   reference/testing

.. toctree::
   :maxdepth: 1
   :caption: About the documentation

   documentation-engineering

Project information
-------------------

:Version: |release|
:License: Apache-2.0
:Repository: https://github.com/VolanticSystems/test-data-workbench
