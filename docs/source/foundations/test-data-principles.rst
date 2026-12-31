====================
Test Data Principles
====================

The design of Test Data Workbench rests on a small number of principles about
what makes generated test data useful. This chapter covers only ideas that the
tool implements.

Referential integrity is the hard part
======================================

Generating a single realistic value is easy; ``Faker`` does it in one call. The
difficulty in relational test data is *between* the rows. An order must point at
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

The ordering in Workbench breaks a cycle and ends in a defined order. A table
that refers to itself works in full: rows point at earlier rows of the same
table. A cycle between tables is broken at a reference that may be null. If
every reference in it is required, no order works, and the constraint check
reports the tables that could not be filled.

Determinism has to be engineered
================================

A system built on random generation is nondeterministic unless determinism is
engineered in. A fixture that changes between runs turns a reproducible test
into a flaky one.

Workbench makes determinism opt-in. With a seed, generation gives the same rows
on any day and operating system, as long as the version of Faker stays the same.
This is covered in :doc:`../concepts/design-principles` and enforced by tests.
Determinism is fragile.
A single embedded timestamp or set-iteration ordering leak defeats it, so those
leaks are closed in the code.

Uniqueness under generation
===========================

Columns with unique constraints (an ``email``, a ``username``) cannot simply be
generated independently, because random generation will eventually collide.
Generators for tables with unique constraints remember the values they have
produced and make a new row on collision, treating values that differ only in
case as equal. The constraints come from the schema, unique indexes included, not
from column names, and may span several columns. A duplicate in a unique column
fails the insert.

Realism versus simplicity
=========================

There is a tension between data that is realistic (catches real edge cases,
supports integration and load testing) and data that is simple (easy to read,
fast, predictable). The right point between them depends on what the data is
for.

Workbench produces realistic output by default and keeps it fully editable, so
you can move toward simplicity where you want it. Because the output is
generator source code, tuning the realism of a column is a code edit.

Coverage before perfection
==========================

For test data, coverage matters more than perfection. A dataset that populates
every table adequately is more useful than one that populates some tables well
and leaves the rest empty because the tool did not understand them. The
:doc:`../concepts/fallback-ladder` applies this principle.
