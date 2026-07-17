=============
API Reference
=============

This page is generated from the source docstrings with
`sphinx.ext.autodoc <https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html>`_.
It covers the modules that make up the engine described in
:doc:`../concepts/architecture`: the internal data models, the schema
analyzer, the generator factory, the post-generation constraint check, and
the defensive fallback manager. The REST surface built on top of these
modules is documented separately in ``/docs`` (Swagger UI) when the FastAPI
app is running; see :doc:`../technologies/fastapi`.

.. contents::
   :local:
   :depth: 1

Core data models
==================

.. automodule:: test_data_workbench.core.models
   :members:
   :undoc-members:
   :show-inheritance:

Schema analyzer
==================

.. automodule:: test_data_workbench.adaptation.schema_analyzer
   :members:
   :undoc-members:
   :show-inheritance:

Generator factory
====================

.. automodule:: test_data_workbench.adaptation.generator_factory
   :members:
   :undoc-members:
   :show-inheritance:

Constraint check
===================

.. automodule:: test_data_workbench.adaptation.constraint_check
   :members:
   :undoc-members:
   :show-inheritance:

Defensive generator manager
==============================

.. automodule:: test_data_workbench.core.defensive_manager
   :members:
   :undoc-members:
   :show-inheritance:
