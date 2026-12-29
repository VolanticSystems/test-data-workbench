=============
CLI Reference
=============

All functionality is available through the single ``tdw`` command. Run
``tdw --help`` or ``tdw <command> --help`` for the authoritative, installed help
text; this page is an overview.

Every command exits with 0 on success and 1 on failure. An unknown option exits
with 2, and Ctrl-C with 130.

``tdw analyze``
===============

Reflect a database schema and report what the tool infers about it.

.. code-block:: bash

   tdw analyze <connection_string> [--format table|json|summary]
                                   [--output FILE] [--metadata-only]
                                   [--schema NAME]

- ``connection_string`` is a SQLAlchemy URL (``sqlite:///shop.db``,
  ``postgresql://user:pass@host/db``). Special characters in the password must
  be percent-encoded, for example ``@`` as ``%40``.
- ``--format`` selects the report style. ``table`` is the rich default;
  ``json`` is machine-readable; ``summary`` is a short digest. With ``json``,
  progress messages go to standard error, so the output can be piped.
- ``--output`` saves the result to a file: the full report with
  ``--format json``, and otherwise a short YAML summary with the entity type of
  each table.
- ``--metadata-only`` reflects structure without issuing any SQL that reads row
  data. See :doc:`../concepts/privacy`.
- ``--schema`` reads a database schema other than the default one. If the
  default schema has no tables, the error names the schemas that do.

The report covers tables and inferred entity types, relationships, patterns
found in sampled rows, and columns flagged as potential PII. Tables that could
not be read are named.

``tdw deploy``
==============

Run the full pipeline and write a generator set.

.. code-block:: bash

   tdw deploy <connection_string> [--output DIR] [--schema NAME]
                                  [--metadata-only] [--force]
                                  [--target-time N] [--seed N]

- ``--output`` is the directory to write to. The default is ``generated``.
- ``--schema`` and ``--metadata-only`` work as for ``analyze``.
- ``--force`` overwrites files that already exist. Without it, deploy stops if
  any file it would write is already there, and writes nothing. With it, your
  own edits to those files are lost; to compare, deploy to a new directory.
- ``--target-time`` sets the time budget, in seconds, reported in the phase
  table. A slower run still completes.
- ``--seed`` is accepted and makes no difference to the files, which depend only
  on the schema. To get repeatable *data*, pass ``--seed`` to ``generate.py``.

After writing, deploy prints the result of the constraint check, then what needs
attention and other notes, by table and column. Violations do not change the
exit code. A database that cannot be read, and files that cannot be written, do.

``generate.py``
===============

Deploy writes this script next to the generators. It is not part of ``tdw`` and
needs only Python, Faker and PyYAML.

.. code-block:: bash

   python generated/generate.py [--scenario NAME] [--format json|csv|sql]
                                [--output DIR] [--seed N]

- ``--scenario`` is the name of a file in ``scenarios/``. The default is
  ``testing``.
- ``--format`` defaults to ``json``. ``sql`` writes ``INSERT`` statements for
  the kind of database that was analyzed.
- ``--output`` defaults to the ``data`` directory next to the script. Existing
  data files are replaced.
- ``--seed`` makes the data repeatable.

``tdw demo``
============

Build a small SQLite e-commerce database and run analyze plus deploy against it.
Needs no database of your own.

.. code-block:: bash

   tdw demo [--output DIR] [--seed N] [--force]

- ``--output`` defaults to ``tdw-demo``. The database is ``demo.db`` in it, and
  the generators are in ``generated/``.
- ``--seed`` makes the contents of the database repeatable.
- ``--force`` replaces the database and files of an earlier demo. Without it,
  the command stops if the database already exists.

``tdw validate``
================

Check the structure of a generator (Python) or a scenario (YAML).

.. code-block:: bash

   tdw validate <file_or_dir> [--check-all] [--run] [--strict]
                              [--format detailed|summary|json]

- The file is read, not run. For a generator that means valid syntax, a class
  with ``generate`` and ``__init__`` methods, and none of a short list of
  blocked imports and calls. For a scenario it means an ``entities`` section
  with a valid count for each table.
- ``--run`` also runs each generator and checks that it returns a row. Use it
  only for code you trust.
- ``--check-all`` is needed for a directory. It checks the scenarios in it, and
  the Python files below a directory named ``generators``.
- ``--strict`` treats warnings as errors. Some warnings are matters of style,
  such as code without ``try``/``except``, and generators written by ``deploy``
  get that one as well.

Validation finds mistakes. It is not a security review of untrusted code.

``tdw --version``
=================

Print the installed version.
