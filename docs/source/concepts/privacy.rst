=======================
Privacy and Data Access
=======================

A tool you point at a production database has to be clear about what it reads.
Test Data Workbench is metadata-first, and a flag makes it metadata-*only*.
This chapter states what reads your rows and what does not.

What the analyzer reads
=======================

Analysis has two layers:

Structure comes entirely from the database catalog: tables, columns, types,
keys, indexes and constraints, read through SQLAlchemy's inspector and, for what
the inspector does not report, from the catalog directly. This layer never reads
a row of your data.

Row data is read in two places, both by default:

- One row count per table. For a table with more than 10,000 rows, PostgreSQL's
  own estimate is used if it has one, since counting reads the whole table.
- Up to 100 rows from each of the first five tables, to recognize patterns such
  as email addresses, phone numbers and numbers between 0 and 100.

Both are for the report on your screen, or the file you save with
``tdw analyze --output``. The patterns are described by column name; no sampled
value appears in them. Nothing derived from row contents is written to the
generated files.

Metadata-only mode
==================

Pass ``--metadata-only`` to ``tdw analyze`` or ``tdw deploy`` and the second
layer is switched off completely. In this mode the analyzer issues **zero SQL
statements that read table data**: no ``SELECT``, no ``COUNT``, no sampling. It
works from reflected structure alone. The API has the same option,
``metadata_only``.

.. code-block:: bash

   tdw analyze "postgresql://user:pass@host/db" --metadata-only

Use this mode when you are permitted to read the shape of the data but not the
data itself. The guarantee is verified by a test that captures every SQL
statement executed during a metadata-only analysis and asserts that none of them read a
user table. What you lose is on screen only: row counts show as unknown and no
patterns are reported. The generated files are the same either way.

Passwords
=========

A connection string usually contains a password. The CLI removes it from error
messages (a password shorter than four characters is left alone, since replacing
it would garble ordinary words), and the API never returns or logs a submitted
connection string. A password typed on a command line may still end up in your
shell's history.

PII flagging
============

The analyzer flags columns that are likely to hold personal data, so that a
schema review surfaces them explicitly. Flagging is based on column-name
heuristics (an ``email`` column, an ``ssn`` column, an ``address`` column), which
means it works from metadata alone and therefore functions in metadata-only mode
as well.

The flag is a prompt for human judgment. It is reported as a name-based
heuristic. It will miss PII hidden
behind an unhelpful column name, and it may flag a column whose name suggests
PII but whose contents do not. Treat it as a checklist aid.

What this is not
================

The privacy features here are about *access discipline*: controlling what the
tool reads and showing what is sensitive. They do not include the following,
each of which is a substantial field in its own right.

- Differential privacy: the tool adds no calibrated noise and makes no formal
  privacy guarantee about a generated dataset's relationship to a real one.
- k-anonymity, l-diversity and t-closeness are properties of a release of
  *real* (masked) data. Workbench generates synthetic values from structure; it
  does not transform and release your rows.
- Production-data masking, which preserves the statistical shape of real data
  while anonymizing it, is a different product with a different risk profile.
