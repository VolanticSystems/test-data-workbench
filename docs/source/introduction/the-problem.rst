==========================
The problem with test data
==========================

Every project that touches a database eventually needs data to test against.
It sounds like a small task, but it is a hard one. Understand why before you
evaluate any tool that claims to solve it, this one included.

Three common approaches
=======================

Writing fixtures by hand
------------------------

This is where most projects start, and it works until the schema moves.
Someone adds a not-null column and every fixture in the suite breaks at once.
Someone renames a table and the failures are worse, because they do not show
until runtime.

Hand-written fixtures also tend to be too tidy. Three customers, two orders, no
nulls, no unicode, no apostrophe in a surname, no fifty-thousand-row table that
makes a query plan collapse. The suite passes because the data was chosen, consciously or not, to make it pass.
Then production supplies data nobody chose.

Copying production data
-----------------------

This solves realism instantly, which is why it is tempting, and it creates a
far worse problem. Real customer records on a developer laptop, in a CI log, or
in a staging database that was never hardened are a privacy incident waiting to
happen. Under the GDPR, such an incident may have to be reported.

The usual answer is to anonymise the copy first. That is harder than it
sounds. Removing names and email addresses does not remove identifiability:
re-identification of individuals from datasets stripped of direct identifiers
is a well-documented result, because combinations of ordinary attributes are
far more unique than intuition suggests. Anonymisation done properly is a
research problem.

Generating rows at random
-------------------------

The moment data becomes relational, randomness stops being enough. A database
enforces referential integrity, so a row in ``orders`` naming a customer who
does not exist is rejected by the engine.

That constraint has structure. Foreign keys define a directed graph over the
tables, and valid insertion order is a topological ordering of that graph.
Deriving it is mechanical bookkeeping. A person gets it wrong on a schema of any
size, so it should be left to a machine.

The cost they share
===================

All three approaches carry the same hidden expense. Test data is not written
once. A schema changes, and whichever approach a team picks has to be
maintained against it indefinitely, by hand, usually by whoever least wants the
job. The initial effort is visible and gets budgeted. The maintenance is
neither.

Continue with :doc:`the-approach` for how this tool answers the problem, or
:doc:`scope` for where it stops.
