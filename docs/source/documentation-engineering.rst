========================
How these docs are built
========================

This documentation is built and checked in the same way as the code it
describes.

The build must pass
===================

The site is built with `Sphinx <https://www.sphinx-doc.org/>`_ and the
`Sphinx Book Theme <https://sphinx-book-theme.readthedocs.io/>`_, from
reStructuredText sources under
``docs/source/``. It is compiled and deployed to GitHub Pages by a GitHub
Actions workflow on every push to ``main``.

The build runs with warnings treated as errors:

.. code-block:: bash

   sphinx-build -b html -W --keep-going docs/source docs/_build/html

With the ``-W`` flag, a broken cross-reference, a malformed heading, or a link
to a page that no longer exists fails the build, like a failing test.
Documentation that does not build is not deployed.

Generated API reference
=======================

The API reference is generated directly from the source with Sphinx autodoc. It
reads the classes, signatures, and docstrings from the installed package, so it
changes when the code changes.

Chapters written against the code
=================================

Each technology chapter was written against the specific module that uses the
library in question, and describes how the library is used here. The concept
chapters state the known limits of the tool. The
:doc:`concepts/schema-adaptation` chapter documents its own classification edge
cases, and the :doc:`concepts/privacy` chapter names the guarantees the tool
does *not* make.

Structure
=========

The site is organized by what a reader is trying to do:

- Getting Started takes a reader from nothing to generated data.
- Concepts explains the design decisions and why they were made.
- Foundations covers the principles and the project's lineage.
- Technology Stack justifies each dependency in the context of the system.
- Reference is the lookup material (CLI, API, testing).

Diagrams are authored as text (Mermaid) and rendered in-page, so they live in
version control alongside the prose and change with it.

Review and CI
=============

The documentation is a versioned part of the project and changes with the code,
in the same commits. CI catches a build that breaks and regenerates the API
reference. Whether the prose is still true is checked in review.
