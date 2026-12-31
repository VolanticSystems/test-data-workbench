==================
The approach taken
==================

Most test-data tools ask you to describe your data before they will produce
any: a configuration file, a schema definition, a set of rules about which
column means what.

The database already contains a complete, machine-readable description of its
own structure. Tables, columns, types, nullability, primary keys, and the
foreign-key relationships between them all sit in the catalog. The database
maintains it and enforces it, so it is current. A second description written by
a developer duplicates it by hand, has to be kept synchronised, and soon drifts.

Test Data Workbench treats the schema as the specification.

How it works
============

Reading the schema
------------------

The tool connects to the database and reads its catalog: what tables exist,
what columns they hold, which are nullable, which are keys, and how they
reference one another. This is a standard database capability, and it means the
starting point is accurate and current.

Inference over naming and structure
-----------------------------------

Structure alone does not say what a column *means*. A ``VARCHAR(255)`` could
hold an email address, a product name, or a postcode, and the code that
produces a plausible value differs in each case. The tool reads that from the
name, within what the declared type allows, so a text column called
``email_address`` gets email addresses and one called ``created_at`` gets
timestamps.

This is heuristic, and heuristics are sometimes wrong. That is why the output
is code.

Code as the output
------------------

The tool emits generator *source code* instead of serving rows from behind an
API.

Because the output is ordinary readable Python, you can review it, edit it, and
commit it alongside the tests it feeds. When the inference guesses wrong, and on
an unfamiliar schema it eventually will, you correct one line of Python. You do
not have to express the exception in a configuration language. The tool's
judgment is a first draft that you own.

Ordering from foreign keys
--------------------------

Because foreign keys form a directed graph, generation order comes from a
topological sort of that graph. Nobody has to remember which tables depend on
which. Parents are generated before children, and foreign keys
are filled from the parents' actual rows, so what comes out can be inserted.
Some rules are not followed, ``CHECK`` constraints first among them; see
:doc:`scope`.

Generated values
----------------

The schema supplies structure and the generators supply plausible values.
Existing rows are never copied into the output, so there is no anonymisation
step to get wrong. By default the analyzer does count rows and read a bounded
sample of them, to describe patterns such as email addresses on screen. Where
even that is not permitted, metadata-only mode issues no queries against table
contents at all.
:doc:`../concepts/privacy` covers the guarantee and its limits.

The three design principles
===========================

:doc:`../concepts/design-principles` examines them in full:

- Generated code is the product. You own the source.
- Degrade, never fail. A column the tool does not recognise gets a plainer
  value instead of a stack trace, and what could not be done is reported.
- Determinism on demand. The same seed gives the same rows with the same
  version of Faker, so a fixture that fails in CI fails identically on a
  developer machine.

:doc:`../concepts/architecture` follows the pipeline end to end.
:doc:`scope` sets out where this approach stops being the right one.
