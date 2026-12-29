=============
API Reference
=============

This page is generated from the source docstrings with
`sphinx.ext.autodoc <https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html>`_.
It covers the modules that make up the engine described in
:doc:`../concepts/architecture`: the internal data models, the schema
analyzer, the generator factory and the two modules it relies on for values and
names, and the constraint check. The last section is the defensive generator
manager, a library class that the pipeline does not use. The REST surface built
on top of the engine is documented separately in ``/docs`` (Swagger UI) when the
FastAPI app is running; see :doc:`../technologies/fastapi`.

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

Column values
===================

.. automodule:: test_data_workbench.core.values
   :members:
   :undoc-members:
   :show-inheritance:

Safe names
===================

.. automodule:: test_data_workbench.core.identifiers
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
