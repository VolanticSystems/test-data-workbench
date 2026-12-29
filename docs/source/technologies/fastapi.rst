=======
FastAPI
=======

Why FastAPI
-----------

The engine, ``SchemaAnalyzer``, ``GeneratorFactory`` and ``RapidAdapter``, is
reachable primarily through the ``tdw`` command registered in
``pyproject.toml`` under ``[project.scripts]``. FastAPI
gives that same engine a second, optional way in: a teammate's script, a
browser hitting ``/docs``, or a CI job can call ``POST /v4/schema/analyze`` or
``POST /v4/deployment/rapid`` over HTTP without shelling out to the CLI.

It was picked over hand-rolling a Starlette app, or reaching for a WSGI
framework, because it turns work already being done for another reason,
writing Pydantic request and response models (see :doc:`pydantic`), directly
into two things for free: request validation, and an OpenAPI document that
``/docs`` (Swagger UI) and ``/redoc`` (ReDoc) render without a separate
schema-writing step. Nothing about the API layer needed to be described twice.

The CLI remains primary. There is no console-script entry for the API in
``pyproject.toml``; starting it is a deliberate, separate action (see
`Limits of access`_). It is meant for the machine it runs on: it has no
authentication, and it connects to databases and writes files for whoever can
reach it.

The idea underneath
--------------------

FastAPI is built on **ASGI**, the Asynchronous Server Gateway Interface. ASGI
is the async successor to **WSGI** (`PEP 3333
<https://peps.python.org/pep-3333/>`_), the older synchronous calling
convention between a Python web application and its server: under WSGI, one
worker (a thread or process) is occupied for the full duration of one request,
so serving many slow, I/O-bound connections at once means provisioning many
workers. Under ASGI, a single process runs an event loop that holds many
in-flight requests as suspended coroutines, resuming each one exactly when its
I/O (a network read, a database round trip) completes. Uvicorn, the ASGI
server this project depends on (``uvicorn>=0.24.0`` in ``pyproject.toml``), is
what actually runs that event loop; FastAPI (via Starlette) is the application
that speaks the ASGI protocol to it. The specification itself lives at the
`ASGI documentation <https://asgi.readthedocs.io/en/latest/>`_.

The important nuance: this is **concurrency, not parallelism**. One event loop
means one thread making progress on many requests by interleaving them at
``await`` points, not multiple requests literally executing Python bytecode at
the same instant. A coroutine that never actually yields, because it is doing
synchronous, blocking work instead of awaiting real I/O, blocks that entire
loop, not just its own request. This matters concretely for this codebase; see
`Plain functions for blocking work`_.

FastAPI's other core idea is **dependency injection**: a path operation can
declare a parameter as ``Depends(some_callable)``, and FastAPI resolves and
calls it per request, commonly used for shared database sessions,
authentication, or pagination parameters. It is worth naming here because it
is one of FastAPI's signature features, but it is also worth being precise
that none of the five routers in this project use it. Grepping
``src/test_data_workbench/api/`` for ``Depends`` turns up nothing; every
handler here is self-contained, either calling straight into the core engine
or building its response directly.

The third idea is the **OpenAPI document as a generated contract rather than a
hand-maintained one**. FastAPI walks every path operation, its declared
``response_model``, and the Pydantic field metadata behind it, and builds a
JSON Schema-based document from that, per the `OpenAPI Specification
<https://spec.openapis.org/oas/v3.1.0>`_ (formerly "Swagger"). Nobody edits
that document by hand; it is a byproduct of type hints that were going to
exist anyway for validation.

How it fits this project
-------------------------

``src/test_data_workbench/api/main.py`` builds one ``FastAPI`` instance and
mounts five routers on it, one per concern. They call directly into the same
analyzer, generator factory, validators and templates the CLI uses (see
:doc:`../concepts/architecture`); the API is a second door onto the same
engine, not a parallel implementation of it.

App construction and lifespan
------------------------------

``main.py`` builds the app with an ``@asynccontextmanager`` lifespan function,
the current FastAPI-recommended replacement for the older
``@app.on_event("startup")`` style:

.. code-block:: python

   @asynccontextmanager
   async def lifespan(app: FastAPI):
       app.state.feature_flags = FeatureFlags()
       app.state.defensive_manager = DefensiveGeneratorManager(app.state.feature_flags)
       yield


   app = FastAPI(
       title="Test Data Workbench API",
       description="Analyzes a database schema and generates Python test data generators for it.",
       version=__version__,
       lifespan=lifespan,
   )

``app.state`` holds two objects that live as long as the process. Only
``/health`` reads them, to report the enabled features and the manager's
counters. No endpoint registers a generator with the manager, so those counters
stay at zero. The handler reads both through ``getattr(app.state, ..., None)``,
so it still answers if the lifespan has not run, for example under a test
harness that does not enter ``app`` as a context manager.

Router organisation and versioned prefixes
--------------------------------------------

``api/endpoints/`` has one module per area, ``schema``, ``generators``,
``templates``, ``validation``, ``deployment``, each exporting a bare
``APIRouter()``. ``main.py`` mounts all five under a versioned prefix with a
tag for OpenAPI grouping:

.. code-block:: python

   app.include_router(schema_router, prefix="/v4/schema", tags=["Schema Analysis"])
   app.include_router(generator_router, prefix="/v4/generators", tags=["Generator Creation"])
   app.include_router(template_router, prefix="/v4/templates", tags=["Templates"])
   app.include_router(validation_router, prefix="/v4/validation", tags=["Quality Gates"])
   app.include_router(deployment_router, prefix="/v4/deployment", tags=["Rapid Deployment"])

This is what gives ``/docs`` its grouped, tagged Swagger UI with no manual
OpenAPI authoring: FastAPI walks the routers, their path operations, and the
tags attached at mount time to build the document. Two routes, ``/`` and
``/health``, are registered directly on ``app`` in ``main.py`` instead of
through a router.

Request and response models
-----------------------------

Every request body, and most responses, is a Pydantic ``BaseModel`` defined in
``api/models.py``. That boundary, Pydantic at the edge and dataclasses
everywhere else in the codebase, is covered in depth in :doc:`pydantic`; this
page only notes the mechanics that are FastAPI's rather than Pydantic's.

``response_model=`` on a path operation is what ties a handler's return value
to a schema FastAPI validates the outgoing response against and documents in
``/docs``:

.. code-block:: python

   @router.post("/analyze", response_model=SchemaAnalysisResponse)
   def analyze_production_schema(request: SchemaAnalysisRequest):
       ...

Plain functions for blocking work
-----------------------------------

That handler is ``def``, not ``async def``, and the difference matters. The
engine uses synchronous database drivers, so analyzing a schema blocks whatever
thread it runs on. FastAPI awaits an ``async def`` handler on the event loop,
where one slow database would stop the server from answering anyone. It runs a
plain ``def`` handler in a thread from a pool, and the loop stays free.

All endpoints in the five routers are plain functions. Where the engine's
own methods are ``async def``, the handler runs them to completion in its
thread:

.. code-block:: python

   schema = asyncio.run(SchemaAnalyzer().analyze_production_schema(
       connection_string,
       metadata_only=request.metadata_only,
       schema=request.database_schema,
       timeout=request.connection.timeout,
   ))

``tests/test_hostile_input.py`` checks this with a server that accepts
connections and never answers: while one request waits for it, ``/health`` still
responds.

Remembered analyses
---------------------

``POST /v4/schema/analyze`` stores the result in ``api/analyses.py`` and returns
an ``analysis_id``. The generator endpoints work on a stored analysis:

.. code-block:: json

   {"analysis_id": "5f0c2a7e9b1d4c3f8a6e0d2b7c4f1a9e", "entities": {"orders": 20}, "seed": 42}

They also accept a ``database_name``, and use the latest analysis if neither is
given. Two databases can have the same name, on different servers for instance.
A name that fits more than one stored analysis gets a ``409`` that asks for the
id, so that nobody receives data for the wrong schema.

The store keeps the 50 most recent analyses, one for each combination of
connection string and database schema. Analyzing again always reads the database
again. Deployments are remembered in the same way, the last 50, so that
``GET /v4/deployment/rapid/{deployment_id}`` can report on them. A deployment
runs within its request: when the response arrives, it is finished. Its files go
to a new directory, ``generated/<deployment_id>/``, below the directory where the
server was started.

Because handlers run in several threads, both stores are guarded by a lock.

Limits of access
------------------

The server is started with ``python -m test_data_workbench.api.main`` and listens
on ``127.0.0.1:8000``. These measures keep it to the machine it runs on:

- **Host names.** ``TrustedHostMiddleware`` refuses requests that are not
  addressed to ``127.0.0.1``, ``localhost`` or ``[::1]``. This stops a web page
  from reaching the API through a domain name that has been pointed at your
  machine.
- **Origins.** A request that carries an ``Origin`` header is refused with a
  ``403`` unless it is the server's own or one of two local development origins,
  ``http://localhost:3000`` and ``http://localhost:8080``. CORS lets pages from
  those two read the responses. The list is in ``main.py``, not in
  configuration.
- **Address.** The start command refuses to listen on an address that other
  machines can reach, unless ``--allow-remote`` is given.

To serve other machines on purpose, use both the option and the names the server
may be reached by:

.. code-block:: bash

   TDW_ALLOWED_HOSTS=testdata.internal python -m test_data_workbench.api.main --host 0.0.0.0 --allow-remote

There is still no authentication after that. Everyone who can reach the server
can use it to connect to databases and write files, so put something in front of
it that checks who is asking.

Two small custom middlewares follow. One does the origin check and limits bodies
to 5 MB: a larger one, or one sent without a length, gets a ``413``. The other
reports how long each request took in an ``X-Process-Time`` header and counts
requests for ``/health``.

Error handling: what a caller actually sees on failure
----------------------------------------------------------

``main.py`` replaces three of FastAPI's default error responses.

- **404.** If an endpoint gave a reason, such as "No analysis found for 'shop'",
  it is passed on. For a path that does not exist, the response lists the
  endpoints that do.
- **422, invalid request.** The standard response repeats the submitted values,
  and one of those may be a connection string with a password in it. The handler
  leaves them out and returns only the error type, the location and the message.
  A field the request model does not have is one such error; see
  :doc:`pydantic`.
- **500.** An unexpected exception gives a fixed message, with no details. The
  details are in the server log.

The schema-analysis and rapid-deployment endpoints treat a database that cannot
be read as an answer, not as a server error. They return ``200`` with
``success: false`` and the reason, in ``analysis_metadata.error`` and ``errors``
respectively. A client cannot rely on the HTTP status code alone for these two;
it has to look at ``success``. The same goes for ``POST /v4/generators/generate``,
where ``success`` is false if a table's generator failed or, unless ``validate``
is turned off, if the rows break a constraint.

Testing the endpoints
------------------------

The API tests use Starlette's ``TestClient`` as a context manager:

.. code-block:: python

   @pytest.fixture
   def client():
       """Create a test client for the FastAPI app."""
       with TestClient(app, base_url="http://localhost") as c:
           yield c

The ``with`` block is not decorative. Entering ``TestClient`` as a context
manager is what triggers the app's ``lifespan`` startup. ``base_url`` is needed
as well: the client otherwise addresses its requests to ``testserver``, which the
host check refuses.

``tests/test_api.py`` covers the basics of each router, ``test_api_generation.py``
the generated code and rows, and ``test_hostile_input.py`` the access limits,
passwords, and malformed input. ``pyproject.toml``'s ``dev`` extra pins
``httpx2`` for the test client. The broader philosophy behind the test suite is
described in :doc:`../reference/testing`.

Sharp edges and limits
-----------------------

**No authentication on any route.** See `Limits of access`_.

**The generator endpoints depend on an earlier request.** ``POST
/v4/generators/create`` and ``POST /v4/generators/generate`` work on a schema
that ``POST /v4/schema/analyze`` has already stored, and answer ``404`` if there
is none.

**Rows are returned in the response body**, so ``generate`` is limited to 10,000
rows and 200,000 values per request, including the parent tables it adds. Larger
volumes belong in the generators that ``tdw deploy`` writes.

**Generated code runs in the server process.** ``generate`` and the constraint
check of a deployment execute the code that was just written from the schema.
Database names can only enter that code as escaped strings; see
:doc:`jinja2`. Code submitted for validation is a different matter: it is parsed
and never run.

**Validation is a structural check, not a security review.** ``POST
/v4/validation/validate-contribution`` looks for the expected class and methods
and a short list of blocked imports and calls, which a determined author could
work around.

**The timeout covers connecting, and only for PostgreSQL.** A query that hangs
after the connection is made keeps its thread. The pool is limited, so enough
of those would still stop the server from answering.

**All server-side state is process-local memory.** The remembered analyses and
deployments and the request count do not survive a restart, and are not shared
if the API is run with more than one worker.

Learn more resources
----------------------

Official documentation
~~~~~~~~~~~~~~~~~~~~~~~~

- `Lifespan Events <https://fastapi.tiangolo.com/advanced/events/>`_: the
  ``@asynccontextmanager`` startup/shutdown pattern used in
  `App construction and lifespan`_.
- `Bigger Applications, Multiple Files
  <https://fastapi.tiangolo.com/tutorial/bigger-applications/>`_: the
  ``APIRouter`` and ``include_router(prefix=..., tags=...)`` pattern behind
  `Router organisation and versioned prefixes`_.
- `Handling Errors <https://fastapi.tiangolo.com/tutorial/handling-errors/>`_:
  custom exception handlers and how they interact with the default error
  paths, background for `Error handling: what a caller actually sees on failure`_.
- `Testing <https://fastapi.tiangolo.com/tutorial/testing/>`_: ``TestClient``
  usage, background for `Testing the endpoints`_.
- `Concurrency and async / await <https://fastapi.tiangolo.com/async/>`_:
  FastAPI's own explanation of when to use ``async def`` and when plain
  ``def``, background for `Plain functions for blocking work`_.
- `The ASGI specification
  <https://asgi.readthedocs.io/en/latest/specs/main.html>`_: the protocol
  FastAPI and Uvicorn speak to each other, referenced in `The idea underneath`_.
- `OpenAPI Specification v3.1.0 <https://spec.openapis.org/oas/v3.1.0>`_: the
  document format FastAPI generates and that Swagger UI (``/docs``) renders.

Tutorials and blogs
~~~~~~~~~~~~~~~~~~~~~

- `What actually blocks your FastAPI event loop
  <https://a-smol-cat.fr/posts/asyncio_and_fastapi>`_: a focused, practical
  walkthrough of the failure mode that plain functions avoid here, a synchronous
  call sitting inside an ``async def`` that is invisible at low request rates and
  serializes everything at higher ones.

Videos
~~~~~~~~

- `Every ASGI Concept In a Single Video
  <https://www.youtube.com/watch?v=TYIRWdgO9QQ>`_ (Code Collider): a from-first-
  principles walkthrough of ASGI itself, the protocol underneath the
  concurrency model described in `The idea underneath`_.
