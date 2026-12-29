====================
Test Data Principles
====================

The design of Test Data Workbench rests on a small number of principles about
what makes generated test data useful. This chapter states them directly and
connects each to how the tool behaves. It is deliberately scoped to ideas the
tool actually implements; it does not survey techniques the tool does not use.

Referential integrity is the hard part
======================================

Generating a single realistic value is easy; ``Faker`` does it in one call. The
difficulty in relational test data is *between* the rows: an order must point at
a user that exists, a product must point at a category that exists. Data that
violates these references is worse than useless, because it breaks the very
foreign-key constraints your system relies on.

Workbench treats referential integrity as a structural property enforced by
generation *order*. Foreign keys discovered during analysis define a dependency
graph, and tables are generated in topological order so that every referenced
row exists before the rows that reference it. The value of a foreign key is then
taken from one of those rows, never made up.

Dependency ordering needs cycle handling
=========================================

A topological sort assumes the dependency graph is acyclic. Real schemas are not
always so obliging: a table can reference itself (a category with a parent
category), and two tables can reference each other. A sort that does not account
for cycles either loops forever or crashes.

The ordering in Workbench breaks a cycle and ends in a defined order rather than
failing. A table that refers to itself works in full: rows point at earlier rows
of the same table. A cycle between tables is broken at a reference that may be
null. If every reference in it is required, no order works, and the constraint
check reports the tables that could not be filled.

Determinism is a feature, not a default
=======================================

A system built on random generation is nondeterministic unless determinism is
engineered in. For test data this matters more than it first appears: a fixture
that changes between runs turns a reproducible test into a flaky one.

Workbench makes determinism opt-in. With a seed, generation gives the same rows
on any day and operating system, as long as the version of Faker stays the same.
This is covered in :doc:`../concepts/design-principles` and enforced by tests.
The important subtlety is that determinism is fragile:
a single embedded timestamp or a single set-iteration ordering leak defeats it,
which is why those leaks are closed deliberately rather than assumed absent.

Uniqueness under generation
===========================

Columns with unique constraints (an ``email``, a ``username``) cannot simply be
generated independently, because random generation will eventually collide.
Generators for tables with unique constraints remember the values they have
produced and make a new row on collision, treating values that differ only in
case as equal. The constraints come from the schema, unique indexes included, not
from column names, and may span several columns. This is a small mechanism
with outsized importance: a duplicate in a unique column fails the insert.

Realism versus simplicity
=========================

There is a genuine tension between data that is realistic (catches real edge
cases, supports integration and load testing) and data that is simple (easy to
read, fast, predictable). Neither end of the spectrum is correct in the
abstract; the right point depends on what the data is for.

Workbench's answer is to produce realistic-by-default output while keeping it
fully editable, so you can dial toward simplicity where you want it. Because the
output is generator source code, tuning the realism of a column is a code edit,
not a limitation of the tool.

Partial and present beats perfect and absent
============================================

The principle that ties the others together, and the one that most distinguishes
this tool: for test data, coverage matters more than perfection. A dataset that
populates every table adequately is more useful than one that populates some
tables beautifully and leaves the rest empty because the tool did not understand
them. The :doc:`../concepts/fallback-ladder` is the direct expression of this
principle in the system's behavior.
