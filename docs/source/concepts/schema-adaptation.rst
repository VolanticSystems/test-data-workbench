=================
Schema Adaptation
=================

Schema adaptation is the step that makes the tool general: given a database it
has never seen, it decides what each table represents and how its columns should
be populated. This chapter describes how that inference works and, just as
important, where it is fallible.

Reflection first
================

Adaptation starts from facts, not guesses. Through SQLAlchemy's inspector the
analyzer reads the concrete structure of the database: tables, columns, types
with their length, precision and allowed values, primary keys, unique
constraints and foreign keys. None of this is inferred; it is read directly from
the schema. Everything the tool decides is built on top of this factual layer.

One database schema is read at a time: the default one, or the one named with
``--schema``. Partitions and SQLite virtual tables, with the tables behind them,
hold data that belongs to another table. They get no generator, and deploy says
so.

Entity classification
=====================

On top of structure, the analyzer assigns each table an *entity type* (user,
customer, product, order, review, category, and a handful of others, with
``unknown`` as the explicit fallback). Classification scores the table's name
against sets of patterns associated with each type and takes the best match.

The entity type has a small job. It sets how many rows a table gets in each
scenario, and it appears in the reports. It does not decide what goes into a
column; that follows from the column itself, as described in
:doc:`fallback-ladder`.

This is a heuristic, and heuristics have edges. The design accepts that
classification will sometimes be wrong and keeps the consequence small: a wrong
row count, which is one number in a YAML file.

A worked limitation
-------------------

A concrete example of the edge, preserved because it is instructive: substring
matching does not always align with human intuition about word membership. A
table named ``categories`` is not matched by the pattern ``category``, because
``categories`` decomposes as ``categori`` + ``es``, and ``category`` is not a
substring of it. The result is that a plainly-named table can land in the
``unknown`` bucket.

This is documented rather than papered over for a reason. An ``unknown`` table
still gets the same quality of values as any other, and the default row count
for its scenario. The classifier being imperfect is survivable by design.

Relationships
=============

Foreign keys are facts from the schema, not guesses from column names. They
decide the order of generation, so that referenced rows exist before the rows
that refer to them, and they decide the values: a foreign key is filled from an
actual row of the parent table.

- **Composite keys** take all their columns from the same parent row. Where two
  keys share a column, such as a tenant id, the second parent is chosen among the
  rows that agree with the first.
- **Self-references**, such as a category with a parent category, point at an
  earlier row of the same table. If the column allows it, some rows have none.
- **One-to-one relations**, where the foreign key is itself unique, use each
  parent row once.
- **Cycles** between tables are broken at a reference that may be null. The table
  holding it is filled before its parent, without that reference.

Unique indexes
==============

A unique index counts as a unique constraint, partial indexes and those on
``lower()`` or ``upper()`` of a column included. Values in unique columns are
kept apart without regard to case. For a partial index both rules are stricter
than the database, which costs nothing but a little variety. Indexes on other
expressions are named in the notes and not followed.

The scenarios give a table no more rows than its unique keys can hold, counting
the parent rows a key is made of. So a one-to-one table gets no more rows than
its parent.

Patterns in sampled rows
========================

Unless ``--metadata-only`` is given, the analyzer also looks at a small sample
of rows and reports what it recognizes as *business rules*: a column that holds
email addresses or phone numbers, or whose sampled values lie between 0 and 100.
Each comes with a fixed confidence. They are there for you to read. They do not
influence the generated code.

Known fidelity gaps
===================

A few limits are worth stating so they are not mistaken for bugs:

- **Loosely typed columns with non-obvious names.** A column whose name signals
  a date or timestamp (``created_at``, ``*_date``) is generated as a date even
  when it is declared ``TEXT``. A loosely typed column whose name gives no such
  signal is generated from its declared type, so a ``TEXT`` column holding, say,
  encoded JSON becomes text. Correcting it is a one-line edit in the generated
  code.
- **CHECK constraints** are not taken into account. Deploy names the tables that
  have them, and the generated expression is the place to make them hold.
- **Other rules only the database enforces.** Exclusion constraints, partition
  bounds, unique indexes on other expressions and the ``CHECK`` rules of
  PostgreSQL domains are named in the notes and not followed. Triggers are not
  looked at.
- **Unusual types.** A type the tool does not know gets a placeholder, and
  deploy names the column.
- **Small unique ranges.** A unique column runs out when its type has fewer
  values than you ask for rows. The scenarios allow for that, but a count you
  raise yourself may not. The generator then returns the rows it has, with a
  warning that names the columns, and ``generate.py`` exits with 1.
- **Unique values the database computes**, and PostgreSQL's ``NULLS NOT
  DISTINCT``, are named in the notes and not followed.
- **Cycles of required references** cannot be filled. None of the tables in the
  cycle can have the first row.
- **Rows already there.** Keys count from 1, so the data is meant for empty
  tables.

The post-generation constraint check (see :doc:`architecture`) reports the
violations it can see. ``CHECK`` constraints are not among them.
