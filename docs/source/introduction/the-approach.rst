==================
The approach taken
==================

Most test-data tools ask you to describe your data before they will produce
any: a configuration file, a schema definition, a set of rules about which
column means what.

Look at that request directly and it is strange. The database already contains
a complete, authoritative, machine-readable description of its own structure.
Tables, columns, types, nullability, primary keys, and the foreign-key
relationships between them all sit in the catalog, maintained by the database
itself and guaranteed to be current, because the engine enforces it. Asking a
developer to write a second description is asking them to duplicate something
that already exists, by hand, and then keep the copy synchronised forever. It
drifts within the first week.

Test Data Workbench inverts the order of operations. The schema is treated as
the specification, because it already is one.

What that looks like in practice
================================

Reflection rather than declaration
----------------------------------

The tool connects to the database and reads its catalog: what tables exist,
what columns they hold, which are nullable, which are keys, and how they
reference one another. This is a standard capability, not a trick, and it
means the starting point is always accurate and always current.

Inference over naming and structure
-----------------------------------

Structure alone does not say what a column *means*. A ``VARCHAR(255)`` could
hold an email address, a product name, or a postcode, and the code that
produces a plausible value differs in each case. The tool reads that from the
name, within what the declared type allows, so a text column called
``email_address`` gets email addresses and one called ``created_at`` gets
timestamps.

This is heuristic, and heuristics are sometimes wrong. That admission is not a
footnote; it drives the next decision.

Code as the output
------------------

The tool emits generator *source code* rather than rows from behind an API.
This is the design decision everything else rests on.

Because the output is ordinary readable Python, you can read it, diff it,
review it, edit it, and commit it alongside the tests it feeds. When the
inference guesses wrong, and on an unfamiliar schema it eventually will, the
correction is one obvious line of Python rather than an argument with a
configuration language about how to express an exception. The tool's judgment
becomes a first draft you own, not a black box you negotiate with.

Ordering derived, not guessed
-----------------------------

Because foreign keys form a directed graph, generation order comes from a
topological sort of that graph rather than from anyone's memory of which
tables depend on which. Parents are generated before children, and foreign keys
are filled from the parents' actual rows, so what comes out can be inserted.
Some rules are not followed, ``CHECK`` constraints first among them; see
:doc:`scope`.

Values invented, not copied
---------------------------

The schema supplies structure and the generators supply plausible values.
Existing rows are never copied into the output, so there is no anonymisation
step to get wrong. By default the analyzer does count rows and read a bounded
sample of them, to describe patterns such as email addresses on screen. Where
even that is not permitted, metadata-only mode issues no queries against table
contents at all.
:doc:`../concepts/privacy` covers the guarantee and its limits.

The three ideas underneath
==========================

Examined in full in :doc:`../concepts/design-principles`:

- **Generated code is the product.** Source you own, not rows behind an API.
- **Degrade, never fail.** A column the tool does not recognise gets a plainer
  value rather than a stack trace, and what could not be done is reported.
- **Determinism on demand.** The same seed gives the same rows with the same
  version of Faker, so a fixture that fails in CI fails identically on a
  developer machine.

:doc:`../concepts/architecture` follows the pipeline end to end.
:doc:`scope` sets out where this approach stops being the right one.
