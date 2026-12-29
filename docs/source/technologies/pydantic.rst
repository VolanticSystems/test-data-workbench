========
Pydantic
========

Test Data Workbench's primary interface is the ``tdw`` command line tool; the
FastAPI layer described in :doc:`fastapi` is an optional second interface
that lets a team member run the same schema-analysis and generation
operations over HTTP. The moment an operation is reachable over HTTP, its
input is no longer something the program controls: a JSON body can be
missing fields, hold the wrong type, or simply be malformed. Pydantic is the
library that turns that untrusted JSON into a checked Python object, or a
clear rejection, before any of the project's own code runs against it.

``pyproject.toml`` pins ``pydantic>=2.5.0``, and it is a narrow dependency
here. Only one file in this codebase imports it:
``src/test_data_workbench/api/models.py``. Pydantic's job is confined to
describing what a request into, and a response out of, the FastAPI app looks
like; it is not a general-purpose data layer for the project.

The idea underneath
--------------------

The concept behind Pydantic has a name: parse, don't validate, from Alexis
King's 2019 essay of the same title. A validator looks at a value and
answers a yes/no question, "is this shaped correctly", then hands the caller
back the exact same loosely typed value it was given. A parser looks at the
same value and returns something new and more specific, or explains why it
could not; from that point on the caller holds a value whose type already
proves the properties that mattered. King's argument is that pushing this
parsing step to the boundary, and carrying the resulting trusted type inward
rather than re-checking loosely typed data at every function along the way,
is what makes illegal states unrepresentable elsewhere in the program.

That is the shape of a Pydantic ``BaseModel``. Constructing a
``SchemaAnalysisRequest`` from a request body either returns an object an
endpoint function can use without another type check, or raises a
``ValidationError`` before the endpoint body runs at all; nothing downstream
has to ask whether ``request.connection.connection_string`` is really a
string again.

There is a second, more mechanical idea worth naming alongside it. Python
type hints (``str``, ``Optional[int]``, and the rest) are, by design, not
enforced by the interpreter. PEP 484, which introduced them, is explicit that
they exist for static analysis: a tool such as mypy reads the annotations and
reasons about the program before it runs, while the interpreter itself
ignores them completely at runtime. A function annotated
``def f(x: int)`` will run ``f("not an int")`` without complaint; nothing in
the language stops it. Pydantic's contribution is closing exactly that gap
for the boundary it owns: it reads the same annotations a type checker would,
but enforces them the moment a model is constructed, coercing what it safely
can and raising a structured error for the rest. A static checker's
guarantee is about the code as written, and only holds if every caller was
also checked; a runtime parse is a guarantee about the actual value that
arrived, checked once, at the moment of construction, regardless of where the
data came from.

Pydantic v2 moved that runtime enforcement into a separate package written in
Rust, ``pydantic-core``, called from the Python ``BaseModel`` layer. The
``BaseModel``, ``Field``, and ``ConfigDict`` API this project uses is the
Python surface over that engine.

How it fits this project
-------------------------

``src/test_data_workbench/api/models.py`` defines one ``BaseModel``
subclass per request or response shape the FastAPI app accepts or returns:
``DatabaseConnection``, ``SchemaAnalysisRequest``/``SchemaAnalysisResponse``,
``GeneratorCreationRequest``/``GeneratorCreationResponse``,
``TeamTemplate``/``TeamTemplatesResponse``,
``DataGenerationRequest``/``DataGenerationResponse``,
``ContributionValidationRequest``/``ContributionValidationResponse``,
``HealthCheckResponse``, and
``RapidDeploymentRequest``/``RapidDeploymentResponse``.

The rest of the system, ``core`` and ``adaptation``, is built on plain
``@dataclass`` types instead (``EntityType`` and ``ConstraintType`` are plain
``Enum`` classes); see :doc:`python` for that side of the split. Pydantic
sits at exactly one seam: a request arrives as a ``BaseModel``, an endpoint
function calls into dataclass-based core code, and the result is packaged
back into a ``BaseModel`` on the way out. The ``tdw`` CLI, the project's
primary interface, never crosses that seam.

Model definitions and field types
----------------------------------

Every model in ``api/models.py`` is a ``BaseModel`` subclass and uses the
same ``typing`` module spellings the rest of the codebase favors (see
:doc:`python`): ``Optional[int]``, ``Dict[str, Any]``, ``List[str]``, and so
on, rather than the newer ``|`` union syntax. ``SchemaAnalysisRequest`` shows
the common pattern, including composing one model inside another:

.. code-block:: python

   class SchemaAnalysisRequest(RequestModel):
       """Request for schema analysis."""
       connection: DatabaseConnection
       metadata_only: bool = Field(False, description="Read structure only, never table contents")
       database_schema: Optional[str] = Field(None, description="A database schema other than the default one")

A field without a default, or with ``Field(...)``, is required; a concrete
default, as on ``metadata_only`` and ``database_schema``, makes it optional. The
``description`` on each field is not decoration: it is what
populates the parameter descriptions FastAPI writes into the generated
OpenAPI schema, and therefore what a reader sees in ``/docs``. Response
models mostly skip ``Field()`` and rely on bare annotations
(``success: bool``, ``tables_found: int``), since a response is constructed
by the project's own code rather than parsed from an untrusted request; there
is nothing there to default or coerce.

ConfigDict and the json_schema_extra example
----------------------------------------------

Every model that needs configuration sets it with the v2
``model_config = ConfigDict(...)`` class attribute, not the v1-style nested
``class Config:``. Its most visible use is attaching a worked example to the
schema. The others are ``populate_by_name``, described below, and
``extra="forbid"`` on ``RequestModel``, the base class of the request models:

.. code-block:: python

   class RequestModel(BaseModel):
       """Refuses unknown fields. Ignoring a misspelled metadata_only would read data that should not be read."""
       model_config = ConfigDict(extra="forbid")

A request model then adds its own example:

.. code-block:: python

   class DatabaseConnection(RequestModel):
       """Database connection information."""
       model_config = ConfigDict(json_schema_extra={
           "examples": [{
               "connection_string": "postgresql://user:pass@localhost:5432/dbname",
               "timeout": 30,
           }]
       })

       # Secret, so that the password in it never appears in a response or a log.
       connection_string: SecretStr = Field(..., description="Database connection string")
       timeout: int = Field(30, ge=1, le=300, description="Seconds to wait for a PostgreSQL connection")

Because FastAPI builds its OpenAPI document straight from these models, that
example shows up directly in the ``/docs`` Swagger UI without any separate
documentation-writing step. It lives in the same file, next to the field
definitions it illustrates, so a change to the shape and a change to its
example are one edit rather than two that can drift apart.

A secret that does not print itself
-------------------------------------

``connection_string`` in that model is a ``SecretStr``. Printing it, logging the
model or putting it in a response shows ``**********``. Code that needs the value
has to ask for it by name, ``get_secret_value()``, which makes every place that
handles the password easy to find.

The same model has the one custom validator in the project. It refuses a SQLite
path on another machine, because opening one would make the server log in there:

.. code-block:: python

   @field_validator("connection_string")
   @classmethod
   def refuse_network_files(cls, value: SecretStr) -> SecretStr:
       """A SQLite path on another machine would make this one log in there."""
       try:
           url = make_url(value.get_secret_value())
       except Exception:
           return value  # Reported when connecting, without repeating the value.
       path = unquote(url.database or "").replace("\\", "/")
       if url.get_backend_name() == "sqlite" and path.startswith(("//", "/??/")):
           raise ValueError("SQLite files on network paths are not supported")
       return value

Aliasing around a name collision
----------------------------------

``DataGenerationRequest`` has one field worth reading closely:

.. code-block:: python

   class DataGenerationRequest(RequestModel):
       """Request for test data generation."""
       model_config = ConfigDict(populate_by_name=True, json_schema_extra={...})

       analysis_id: Optional[str] = Field(None, description="Id returned by POST /v4/schema/analyze")
       database_name: Optional[str] = Field(None, description="Database name, instead of analysis_id; ...")
       seed: Optional[int] = Field(None, description="The same seed gives the same rows")
       scenario: str = Field("testing", description="Scenario that sets the counts when entities is omitted")
       entities: Optional[Dict[str, Annotated[int, Field(ge=1)]]] = Field(None, description="Table name to row count")
       format: Literal["json", "csv", "sql"] = Field("json", description="Output format")
       validate_output: bool = Field(True, description="Validate generated data", alias="validate")

The Python attribute is ``validate_output``; the wire field, what a client
actually sends and what appears in the OpenAPI schema, is ``validate``, via
``alias="validate"``. ``validate`` reads naturally from an API consumer's
side, but the bare word is already overloaded inside this codebase:
``src/test_data_workbench/core/validators.py`` defines ``SchemaValidator``,
``GeneratorValidator``, and ``TeamContributionValidator``, all built around a
shared ``ValidationResult`` dataclass (see :doc:`python`). The flag itself
turns on ``check_constraints`` from ``adaptation/constraint_check.py``. Naming the Pydantic attribute ``validate_output`` instead of
``validate`` keeps that one boolean from colliding, in name only, with the
broader concept of validating a team contribution. ``populate_by_name=True``
is what still allows the model to be built from Python code using the
attribute name ``validate_output`` directly, rather than only accepting the
alias; without it, only ``validate=`` would work as a constructor keyword.
This is v2 vocabulary throughout: the v1 equivalent of ``populate_by_name``
was named ``allow_population_by_field_name``, one of several renames a
reader coming from older Pydantic material will run into.

How FastAPI turns these models into the OpenAPI schema
---------------------------------------------------------

Most path operations declare a ``response_model``:

.. code-block:: python

   @router.post("/analyze", response_model=SchemaAnalysisResponse)
   def analyze_production_schema(request: SchemaAnalysisRequest):

FastAPI reads the request parameter's annotation and the ``response_model``
for every router it mounts, and builds the OpenAPI document from those two
pieces, the same document ``/docs`` renders as Swagger UI (see
:doc:`fastapi`). This is also where the ``json_schema_extra`` examples set
through ``ConfigDict`` surface: FastAPI reads them off the model's
configuration and attaches them to the matching operation in the schema.

Not every path operation gives it a model to read. ``DELETE
/v4/schema/analyze/cache`` and ``GET /v4/schema/status`` in ``schema.py``, and
``GET /v4/deployment/rapid/status``, ``GET /v4/deployment/rapid/{deployment_id}``,
and ``POST /v4/deployment/rapid/benchmark`` in ``deployment.py`` all return a
plain ``dict`` literal with no ``response_model=`` argument at all. The root
endpoint in ``api/main.py`` goes partway there, declaring
``response_model=dict``, which documents "a JSON object" and nothing more
specific. For all of these routes, ``/docs`` has no concrete response schema
to show, and nothing validates the shape of what actually goes out.

Validation error responses
----------------------------

When a request body fails to build one of these models, for example a ``POST
/v4/schema/analyze`` with no ``connection`` key, the client gets an HTTP ``422``
with one entry in ``detail`` per failing field:

.. code-block:: json

   {
     "detail": [
       {
         "type": "missing",
         "loc": ["body", "connection"],
         "msg": "Field required"
       }
     ]
   }

That is FastAPI's standard response with one thing taken out. Pydantic's errors
also carry an ``input`` key with the value that was submitted, and FastAPI
returns it by default. Here that value may be a connection string with a password
in it, so ``api/main.py`` registers its own handler:

.. code-block:: python

   @app.exception_handler(RequestValidationError)
   async def invalid_request_handler(request, exc):
       """The standard response without the submitted values, which may include a password."""
       return JSONResponse(status_code=422, content={"detail": [
           {"type": error["type"], "loc": list(error["loc"]), "msg": error["msg"]} for error in exc.errors()
       ]})

A ``422`` of this kind is a different failure from the ``success: false``
responses described in :doc:`fastapi`: it happens before an endpoint function's
body runs at all, because the request never became a valid model in the first
place. Some endpoints also answer ``422`` themselves, with a plain sentence in
``detail``, for a request that is well-formed but asks for something that does
not exist, such as an unknown table.

The boundary between API models and internal models
------------------------------------------------------

Nothing constructed inside ``core`` or ``adaptation`` is a Pydantic model.
``SchemaInfo``, ``Table``, ``Column``, ``Relationship``, and the rest of
``core/models.py`` are the ``@dataclass`` types described in :doc:`python`.
An endpoint function is where the translation happens in both directions. In
``schema.py``, ``analyze_production_schema`` receives an already validated
``SchemaAnalysisRequest``, calls ``SchemaAnalyzer.analyze_production_schema``
(which returns a dataclass ``SchemaInfo``), folds ``schema.tables`` into
a plain ``dict`` of counts, and only then builds a ``SchemaAnalysisResponse``
to return:

.. code-block:: python

   entity_types = {}
   for table in schema.tables:
       entity_types[table.entity_type.value] = entity_types.get(table.entity_type.value, 0) + 1

   response = SchemaAnalysisResponse(
       success=True,
       analysis_id=analyses.new_id(),
       database_name=schema.database_name,
       tables_found=len(schema.tables),
       entity_types=entity_types,
       relationships_detected=len(schema.relationships),
       analysis_time=elapsed,
       analysis_metadata=schema.analysis_metadata,
   )

Keeping that boundary sharp means Pydantic's validation and JSON-schema
machinery is paid for exactly once, at the edge, rather than threaded
through the analyzer and generator code that does the actual work.

Sharp edges and limits
------------------------

The CLI does not go through Pydantic at all. ``tdw analyze``
(``cli/analyze.py``) imports ``SchemaInfo`` directly from ``core.models`` and
calls ``SchemaAnalyzer`` itself; it never builds, and never needs, a
``SchemaAnalysisRequest`` or ``SchemaAnalysisResponse``. Since the CLI is the
project's primary interface, the runtime-enforcement guarantee this page
describes covers only the optional HTTP path; most uses of this tool never
touch it.

The dataclasses on the other side of that boundary carry no equivalent
guarantee of their own. A ``dataclass``'s generated ``__init__`` does not
check its annotations at construction; the same erasure of type hints at
runtime that motivates Pydantic in the first place applies just as much to a
plain dataclass. ``Column(name=123, data_type=None)`` constructs without
complaint. That split is a deliberate, documented tradeoff (see
:doc:`python`), not an oversight, but it does mean "Pydantic validates the
data" is true of exactly one file in this codebase, not of the system as a
whole.

Closed sets of values are declared with ``Literal[...]``:
``GeneratorCreationRequest.skill_level``, ``DataGenerationRequest.format`` and
``ContributionValidationRequest.contribution_type``. A request with
``"format": "xml"`` is refused with a ``422``. ``scenario`` is a plain ``str``
that the endpoint itself checks against the scenarios it has.

Unknown fields in a request are refused with a ``422``. Pydantic's default is to
ignore them, which would let ``"metadata_olny": true`` pass silently and read the
data the caller meant to protect. ``RequestModel`` turns that off.

A handful of fields are typed ``Dict[str, Any]``:
``SchemaAnalysisResponse.analysis_metadata``, ``HealthCheckResponse.system_info``,
``DataGenerationResponse.data``. Pydantic confirms the outer shape and
stops there; nothing checks what is inside. That is a reasonable choice for
genuinely free-form metadata, but it also means the OpenAPI schema cannot
describe those fields' actual contents.

Numbers and texts that cost something are bounded: ``timeout`` is 1 to 300
seconds, row counts in ``entities`` are at least 1, and submitted code is at most
200,000 characters. ``RapidDeploymentRequest.target_time`` is not, so a target of
``0`` validates. It is only a reporting threshold.

Finally, as covered above, several path operations return a bare ``dict``
with no ``response_model`` at all. For those routes none of Pydantic's
guarantees, request or response, apply; they are ordinary FastAPI JSON
responses that happen to sit next to Pydantic-backed ones in the same file.

Learn more resources
----------------------

**Official documentation**

- `Models <https://pydantic.dev/docs/validation/2.5/concepts/models/>`_:
  how ``BaseModel`` subclasses and field types are declared, on the docs
  version matching this project's ``pydantic>=2.5.0`` pin.
- `Fields <https://pydantic.dev/docs/validation/2.5/concepts/fields/>`_:
  the full ``Field()`` API, including the ``ge`` and ``le`` numeric constraints
  and ``max_length``.
- `Alias <https://pydantic.dev/docs/validation/2.5/concepts/alias/>`_:
  the mechanism behind ``DataGenerationRequest``'s ``alias="validate"``
  and ``populate_by_name``.
- `Configuration <https://pydantic.dev/docs/validation/2.5/concepts/config/>`_:
  ``ConfigDict`` options, including ``json_schema_extra``.
- `FastAPI: Handling Errors <https://fastapi.tiangolo.com/tutorial/handling-errors/>`_:
  the default ``RequestValidationError``/422 behavior, and how to override it as
  this project does.
- `FastAPI: Response Model <https://fastapi.tiangolo.com/tutorial/response-model/>`_:
  how ``response_model=`` drives both response validation and the generated
  OpenAPI schema.
- `PEP 484 <https://peps.python.org/pep-0484/>`_: the type hint
  specification Pydantic enforces at runtime instead of leaving to a static
  checker.

**Tutorials and blogs**

- `Parse, don't validate <https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/>`_:
  Alexis King's essay naming the pattern this page's "The idea underneath"
  section describes.
- `Announcement: Pydantic V2 Release <https://pydantic.dev/docs/validation/2.5/blog/pydantic-v2-final/>`_:
  Samuel Colvin and Terrence Dorsey's account of the ``pydantic-core``
  rewrite in Rust and what changed for users moving from v1.

**Videos**

- `Samuel Colvin - Garbage in → Pydantic → you're golden! Pycon 2023 <https://www.youtube.com/watch?v=05ZRCgyhVXk>`_
  (PyCon Lithuania recording): a talk from Pydantic's creator on the same
  parse-at-the-boundary idea this page covers.
