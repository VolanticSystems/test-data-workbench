============
Installation
============

Requirements
============

- Python 3.10, 3.11, or 3.12
- A SQLAlchemy-supported database to target. SQLite needs nothing extra;
  PostgreSQL support is an optional install.

Install
=======

The recommended install is with ``pipx``, which puts the ``tdw`` command on your
path in an isolated environment:

.. code-block:: bash

   pipx install git+https://github.com/VolanticSystems/test-data-workbench.git

Or into an existing environment with ``pip``:

.. code-block:: bash

   pip install git+https://github.com/VolanticSystems/test-data-workbench.git

.. note::

   A PyPI release (``pip install test-data-workbench``) is on the roadmap. Until
   then, install from the repository as above.

Optional extras
===============

PostgreSQL support pulls in the database driver:

.. code-block:: bash

   pip install "test-data-workbench[postgres] @ git+https://github.com/VolanticSystems/test-data-workbench.git"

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

The ``demo`` command builds a small SQLite database and runs the full analyze-
and-deploy flow against it, which confirms the install end to end.
