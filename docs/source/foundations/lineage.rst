=======================
Lineage and Evolution
=======================

Test Data Workbench is the third generation of a test-data tooling idea. Each
generation kept the goal of realistic relational test data on demand and changed
the approach. The current generation reverses the decision that defined the
first two.

Three generations
==================

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - Generation
     - Approach
     - Defining trait
   * - First (fixed schema)
     - A hand-built e-commerce schema (users, products, orders, reviews) with
       one generator per table.
     - Rich, domain-aware output, for exactly one schema.
   * - Second (AI-assisted)
     - The same fixed schema, plus a language-model layer for contextual value
       synthesis.
     - More believable values, still bound to the built-in schema.
   * - Third (schema-adaptive)
     - No built-in schema. Reflects whatever database it is given and generates
       the generators.
     - Works on schemas it has never seen.

The reversal
============

The first two generations answered "what data should we produce?" by shipping
the answer inside the tool. The schema was part of the product. That made the
output good and the reach narrow: the tool could only populate the one shape of
database it already knew.

The third generation inverts the relationship between tool and schema. The
schema is now an *input*, discovered at runtime through reflection, and the
generators are an *output*, written to fit it. The tool is a generator *of*
generators for any relational schema.

This is why the current codebase shares no modules with its predecessors. It is
a different kind of program that inherited only the goal. It replaced the
earlier fixed-schema generators with a factory.

What was gained and what it cost
================================

The gain is reach. The tool now works against databases nobody anticipated when
it was written.

The cost is certainty. A fixed-schema generator knows what an ``orders`` table
means because someone told it. A schema-adaptive one infers meaning from names
and structure, and inference is fallible. Two design choices reduce that cost:

- With the :doc:`../concepts/fallback-ladder`, a column the tool does not
  understand gets a plainer value instead of failing the run.
- :doc:`../concepts/design-principles` makes generated code the product, so a
  misclassification is a one-line fix.

How it was built
================

The system was built with AI assistance. The architecture, the design decisions
and the review of the result are the work of Volantic Systems.
