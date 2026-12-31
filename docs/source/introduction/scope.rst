====================
Scope and boundaries
====================

A tool is easier to trust when it says plainly what it does not do. This page
sets out where Test Data Workbench fits and where it does not.

Who it is for
=============

The intended user has a database they did not design, or designed long enough
ago that they no longer hold it in their head, and needs plausible data in it
to work against. In practice that covers:

- A developer joining an existing project who needs a populated local database
  before anything else makes sense.
- A team standing up a staging or demo environment that must look real without
  containing anything real.
- Anyone writing integration tests against an actual schema rather than mocks.
- Anyone asked to demonstrate a system to an outside audience without exposing
  a single genuine customer record.

When it is the wrong tool
=========================

It adds little on a schema small enough to cover with hand-written fixtures in
an afternoon. Three tables with obvious columns do not need reflection,
classification, and code generation; twenty lines of setup will do.

It is also the wrong choice when the requirement is *statistical* fidelity:
data whose distributions, correlations, and edge-case frequencies match a real
production dataset closely enough to support analytics work or model training.
This tool produces structurally valid, plausible data. That is a different
guarantee, and the distinction matters if the tests being written are about
data science rather than software behaviour.

What it is not
==============

**Not statistical or machine-learning synthesis.** It does not learn the
distributions of an existing dataset and reproduce them. Values are plausible
for their column, not fitted to your data.

**Not an anonymiser or masking tool.** It never takes production data and
makes it safe. It generates from structure instead, which is a different
answer to the same underlying worry. If you have a legal obligation to work
with masked production data specifically, this does not discharge it.

**Not an ETL pipeline.** It does not move, transform, or migrate data between
systems.

Those are separate products with separate risk profiles. Keeping this scope
narrow is the reason the claims that remain are dependable.

Known limits worth stating
==========================

Reading meaning from names is heuristic. A column whose name conveys nothing
useful gets a plain value of its declared type, so an unconventional naming
scheme gives less realistic data. This is why the output is editable source code
rather than an opaque service: correcting a wrong guess is meant to be a
one-line edit.

``CHECK`` constraints are not taken into account. Deploy says which tables have
them. The same is true of exclusion constraints, partition bounds, rules on
PostgreSQL domains and unique indexes on expressions other than ``lower()`` and
``upper()``: deploy names them and does not follow them. Triggers are not looked
at. Partitions and SQLite virtual tables are left out.

The data is meant for empty tables. Keys count from 1 and would collide with rows
that are already there.

Cyclic foreign keys have no valid topological ordering by definition. The tool
breaks a cycle at a reference that may be null. A cycle of required references
cannot be filled; the tool still writes the generators and reports which tables
got no rows. A table that refers to itself is not a problem.
:doc:`../technologies/sqlalchemy` covers the mechanism and its limits.

One database schema is read at a time.

Supported engines are SQLite and PostgreSQL today.
:doc:`../getting-started/installation` has the current details.

Read :doc:`the-problem` for why this problem is harder than it looks, or
:doc:`the-approach` for how the tool answers it.
