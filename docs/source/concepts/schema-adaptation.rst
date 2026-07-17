=================
Schema Adaptation
=================

Schema adaptation is the step that makes the tool general: given a database it
has never seen, it decides what each table represents and how its columns should
be populated. This chapter describes how that inference works and, just as
important, where it is fallible.

.. contents::
   :local:
   :depth: 1

Reflection first
================

Adaptation starts from facts, not guesses. Through SQLAlchemy's inspector the
analyzer reads the concrete structure of the database: tables, columns and their
types, primary keys, and foreign-key constraints. None of this is inferred; it
is read directly from the schema. Everything the tool decides is built on top of
this factual layer.

Entity classification
=====================

On top of structure, the analyzer assigns each table an *entity type* (user,
customer, product, order, review, category, and a handful of others, with
``unknown`` as the explicit fallback). Classification scores the table's name
against sets of patterns associated with each type and takes the best match.

This is a heuristic, and heuristics have edges. The design accepts that
classification will sometimes be wrong and makes wrongness cheap through the
:doc:`fallback-ladder` and through generated code you can edit. It does not
pretend the classifier is authoritative.

A worked limitation
-------------------

A concrete example of the edge, preserved because it is instructive: substring
matching does not always align with human intuition about word membership. A
table named ``categories`` is not matched by the pattern ``category``, because
``categories`` decomposes as ``categori`` + ``es``, and ``category`` is not a
substring of it. The result is that a plainly-named table can land in the
``unknown`` bucket.

This is documented rather than papered over for a reason. It is exactly the kind
of case where the ladder earns its place: an ``unknown`` table still generates,
one rung lower, from its column names and types. The classifier being imperfect
is survivable by design.

Relationship and rule detection
===============================

Two further inferences ride on the structural layer:

- **Relationships.** Foreign keys are turned into explicit relationships, which
  the Generator Factory uses to order table generation so that referenced rows
  exist before the rows that reference them.
- **Business rules.** Recurring structural shapes become candidate rules: a
  non-null unique ``email``, a numeric column that is always positive. These are
  reported with a confidence and inform generation where they apply.

Known fidelity gaps
===================

Two limits are worth stating so they are not mistaken for bugs:

- **Loosely typed columns.** A column declared ``TEXT`` that happens to hold
  timestamps is generated as text, because the declared type is what the tool
  can see. Correcting it is a one-line edit in the generated code.
- **Primary keys in non-specialized templates.** Tables that fall to a lower
  ladder rung emit random-integer identifiers rather than strictly sequential
  ones. These satisfy type and uniqueness expectations but are not contiguous.

Both are on the roadmap under constraint fidelity, and both are the kind of gap
the "generated code is the product" principle is designed to make trivial to
close in the meantime.
