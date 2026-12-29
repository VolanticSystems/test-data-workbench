===================
The Fallback Ladder
===================

The fallback ladder is the mechanism behind the "degrade, never fail" principle
in :doc:`design-principles`. It is the order in which the tool decides what to
put in a column, from the most informed choice to the plainest.

The steps
=========

.. list-table::
   :header-rows: 1
   :widths: 18 47 35

   * - Step
     - What the column gets
     - Used when
   * - Meaning
     - A value suited to the column's name: an email address for ``email``, a
       first name for ``first_name``, 1 to 5 for ``rating``, a date for
       ``created_at`` even if the column is declared as text.
     - The name matches a known word, and the declared type can hold the value.
   * - Declared type
     - A plain value of that type: text of at most the declared length, an
       integer, a number within the declared precision, a date.
     - The type is known and the name says nothing.
   * - Placeholder
     - ``None`` if the column allows it, otherwise a single word of text.
     - The type is not one the tool knows.

The declared type always decides what is valid. The name only decides what is
plausible within that, so an integer column called ``email_count`` gets integers.
A column with a fixed list of allowed values gets one of those, whatever its
name.

The steps are taken when the code is written, not when it runs. The generated
generator contains only the outcome, one expression per column:

.. code-block:: python

   row = {
       'id': number,
       'username': self.fake.user_name(),
       'email': self.fake.email(),
       'first_name': self.fake.first_name(),
       'last_name': self.fake.last_name(),
       'created_at': self._datetime().isoformat(sep=' '),
   }

To correct a wrong guess, change that expression.

The entity type of the table plays no part in this. It sets the row counts in
the scenarios and appears in reports.

When a whole generator does not compile
=======================================

As a safeguard, the code of every table is compiled before it is written. If
that ever fails, the table gets a simplified generator that looks at types alone
and leaves out the foreign keys, and deploy says so. No schema is known to cause
this.

Degradation you can see
=======================

Graceful degradation has a failure mode of its own: if a fallback masks a bug in
the step above it, the system keeps working while quietly doing the wrong thing.
This is not hypothetical for this codebase. An earlier defect caused a whole
level to be skipped; because the levels below caught every case, the output
looked fine and the bug went unnoticed.

So deploy reports what it could not do well. Under *Notes* it names columns
whose type it has no specific support for, tables that refer to a table that was
not analyzed, tables that were left out, and rules it does not follow, such as
``CHECK`` constraints. Under *Needs attention* it lists what the constraint check
found, including any table whose generator produced no rows, with the reason. Two
tables that each require a row of the other give:

.. code-block:: text

   Constraint check: 0 checks passed, 2 failed

   Needs attention:
     - a: no rows could be generated (needs rows of b first)
     - b: no rows could be generated (needs rows of a first)

Deploy then exits with code 2: the files are written, and some rows would be
refused.

What the ladder is not for
==========================

It covers schemas that can be read but are not fully understood. A database that
cannot be read at all is an error, not a reason to make something up: ``tdw``
says why, exits with a failure code and writes nothing.
