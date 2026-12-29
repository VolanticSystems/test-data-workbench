============
Installation
============

Requirements
============

- Python 3.10, 3.11, or 3.12
- A SQLite or PostgreSQL database to target. SQLite needs nothing extra;
  PostgreSQL support is an optional install.

Install
=======

The recommended install is with ``pipx``, which puts the ``tdw`` command on your
path in an isolated environment:

.. code-block:: bash

   pipx install test-data-workbench

Or into an existing environment with ``pip``:

.. code-block:: bash

   pip install test-data-workbench

The generated code imports Faker, and ``generate.py`` also imports PyYAML. Both
come with a ``pip`` install. A ``pipx`` install keeps them to itself, so the
Python that runs the generated code needs them as well:

.. code-block:: bash

   pip install faker pyyaml

Optional extras
===============

PostgreSQL support pulls in the database driver:

.. code-block:: bash

   pip install "test-data-workbench[postgres]"

   # or, with pipx
   pipx install "test-data-workbench[postgres]"

For development (running the test suite):

.. code-block:: bash

   git clone https://github.com/VolanticSystems/test-data-workbench.git
   cd test-data-workbench
   pip install -e ".[dev]"
   pytest

Verify
======

.. code-block:: bash

   tdw --version
   tdw demo --seed 42

The ``demo`` command builds a small SQLite database in ``tdw-demo/`` and runs
the full analyze-and-deploy flow against it, which confirms the install end to
end. To run it again in the same place, add ``--force``.
