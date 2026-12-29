======
Python
======

Python is the implementation language for the whole system: the schema
analyzer, the generator factory, the CLI, and the optional API. Every
dependency in ``pyproject.toml``, SQLAlchemy for schema reflection, Faker for
values, pandas for pattern detection, Jinja2 for code generation, FastAPI and
Pydantic for the optional HTTP layer, PyYAML, Rich, lives in the
same ecosystem. The project itself has no compiled extension, no second
language, and no separate build toolchain; a contributor who can read
one file can read all of them. This page covers the language features the
codebase actually leans on, not a general Python pitch.

The idea underneath
--------------------

Python's type hints are an instance of gradual typing: a type system that
lets a program mix statically checked and dynamically checked code, so a
codebase can be annotated incrementally rather than all at once or not at
all. PEP 483, "The Theory of Type Hints," lays out that theory, and PEP 484,
"Type Hints," turned it into the concrete syntax and standard-library
``typing`` module Python has used since 3.5.

The detail that matters most for reading this codebase is what gradual
typing deliberately does not do: CPython erases annotations at runtime. A
function declared ``def f(x: int) -> str`` will happily run ``f("not an
int")`` and return whatever it returns; nothing in the interpreter consults
the annotation to stop it. PEP 484 says so explicitly: the hints exist for
static analysis tools, IDEs, and human readers, not for the runtime to
enforce. That single fact is why this project also depends on Pydantic (see
:doc:`pydantic`): Pydantic is the library that reads the same annotations
and, at one specific boundary, actually checks them when an object is built.
Everywhere else in this codebase, an annotation is a claim a static checker
or a reader could verify, not a promise the interpreter keeps.

How it fits this project
-------------------------

Nearly every public function and every dataclass field in ``core`` and
``adaptation`` is type-hinted. Those annotations feed two other things directly:
``sphinx.ext.autodoc``, configured in ``docs/source/conf.py`` and applied to the
engine's modules in
:doc:`../reference/api`, renders them into the API reference without a
separate parameter-documentation step, and Pydantic's ``BaseModel`` classes
in ``api/models.py`` build their request and response validation from
annotated fields the same way. Nothing else in the toolchain reads them; see
`Sharp edges and limits`_.

The src layout
---------------

``pyproject.toml`` declares ``[tool.hatch.build.targets.wheel] packages =
["src/test_data_workbench"]``, and the actual package lives at
``src/test_data_workbench/``, not at the repository root. ``docs/source/conf.py``
has to compensate for it directly:

.. code-block:: python

   # Make the package importable for autodoc (src layout).
   sys.path.insert(0, os.path.abspath("../../src"))

That extra line is the src layout's whole tradeoff in one place. A flat
layout, with the package directory sitting next to ``pyproject.toml``, lets
Python import ``test_data_workbench`` straight out of the working directory,
because the interpreter always puts the current directory on ``sys.path``.
That is convenient and also exactly the failure mode the src layout closes
off: an import that only succeeds because of where a command happens to be
run, which can hide the fact that the package was never actually installed,
that an entry point is missing, or that a dependency did not get pulled in.
Under ``src/``, ``import test_data_workbench`` fails from the repository
root unless the package has been installed, editable or not, exactly as it
would be for anyone else using it. The CI workflows exercise that same path
on every run: ``pip install -e ".[dev]"`` before ``pytest``, ``pip install -e
.`` before the Sphinx build.

Type hints without enforcement
--------------------------------

Type hints appear throughout ``core`` and ``adaptation``, favoring the
explicit ``typing`` module spellings, ``Optional[int]``, ``Dict[str,
List[Any]]``, over the newer ``|`` union syntax. Most of the codebase
sticks to this consistently, but not uniformly: ``cli/analyze.py`` declares
a local variable as ``entity_counts: dict[str, int] = {}``, the lowercase
built-in generic rather than ``typing.Dict``. Several ``cli`` modules
(``main.py``, ``analyze.py``, ``deploy.py``, ``demo.py``,
``validate.py``, ``_seeding.py``) also open with ``from __future__ import
annotations``, which postpones evaluation of every annotation in that file
to a string; ``core`` and ``adaptation`` do not use that import. Neither
choice changes what runs, since annotations are not evaluated for
enforcement either way, but it means the CLI layer and the core layer do not
share one typing style.

No tool in this repository checks whether any of these annotations are
actually true. ``.github/workflows/ci.yml`` runs three jobs, a pytest matrix
across Python 3.10 to 3.12 on Linux and Windows, a coverage run, and a
Postgres integration test, and none of them invoke mypy, pyright, or any
other static checker; there is no ``[tool.mypy]`` section in
``pyproject.toml`` either. That means two things follow directly. First, the
annotations in ``core`` and ``adaptation`` are documentation and
autodoc input, nothing more; they carry the same weight whether they are
right or wrong, because nothing runs to tell the difference. Second, when a
signature and its default disagree, nothing catches it. ``DefensiveGeneratorManager.register_generator``
in ``core/defensive_manager.py`` is typed:

.. code-block:: python

   def register_generator(self, entity_name: str, generator_class: Type,
                         fallback_class: Optional[Type] = None,
                         entity_type: EntityType = EntityType.UNKNOWN,
                         dependencies: List[str] = None) -> None:

``dependencies`` is annotated ``List[str]`` with a default of ``None``, a
value no ``List[str]`` can ever hold. A type checker running in strict mode
would reject this outright; none runs, so it ships. It works at runtime, because
Python never looks at the annotation to begin with.

Dataclasses versus Pydantic
------------------------------

``core/models.py`` defines the system's internal vocabulary as ``@dataclass``
types: ``Column``, ``ForeignKey``, ``Relationship``, ``Table``, ``BusinessRule``,
``PIIColumn``, ``SchemaInfo``, ``ScenarioConfig``, ``AdaptationResult``,
``ValidationResult`` and a few more. Other modules add their own the same way,
such as ``GeneratorSet`` in ``adaptation/generator_factory.py`` and
``ConstraintCheckResult`` in ``adaptation/constraint_check.py``. None of these
are Pydantic models; Pydantic is confined to ``api/models.py``, the one file where
untrusted JSON arrives over HTTP (see :doc:`pydantic` for that side in
detail). Internally, between the analyzer, the factory and the CLI, values are
built by the project's own code, so a plain
``dataclass`` is the lighter-weight choice for the same amount of type
information. The *contents* of a field may still be untrusted: a table name is
whatever the database says it is (see :doc:`jinja2`).

Mutable defaults follow the documented dataclass idiom, ``field(default_factory=...)``,
consistently. ``Column.constraints`` and ``Table.unique_sets`` both
default to an empty list this way; ``FeatureFlags.enabled_features``
defaults to a set literal through a ``default_factory=lambda: {...}``. None
of these use a bare mutable literal as the default value itself, which is
the classic version of this mistake (a default list built once at
``def``-time and then shared, and silently mutated, across every call that
does not pass its own).

A few of these dataclasses add an alternate constructor as a
``@classmethod`` instead of overriding ``__init__``: ``BusinessRule.create``
builds a ``rule_id`` from a truncated ``uuid.uuid4()`` and fills in the
rest, and ``FeatureFlags.safe_mode`` returns an instance with only the
safest feature set enabled:

.. code-block:: python

   @classmethod
   def create(cls, description: str, rule_type: str, columns: List[str],
              confidence: float = 0.8) -> 'BusinessRule':
       return cls(
           rule_id=str(uuid.uuid4())[:8],
           description=description,
           rule_type=rule_type,
           affected_columns=columns,
           confidence=confidence
       )

This keeps the generated ``__init__`` as the one place field defaults live,
while giving call sites a named, more specific way to build a common case.

Enums for closed vocabularies
--------------------------------

``core/models.py`` defines two ``Enum`` classes for values that should never
be arbitrary strings: ``EntityType`` (eleven members: ``USER``,
``CUSTOMER``, ``PRODUCT``, and so on down to ``UNKNOWN``) and
``ConstraintType`` (``PRIMARY_KEY``, ``FOREIGN_KEY``, ``UNIQUE``,
``NOT_NULL``, ``CHECK``, ``INDEX``). They are used for real membership
checks, not just labels; ``Column.is_primary_key`` is exactly
``ConstraintType.PRIMARY_KEY in self.constraints``, which only works, and
only means what it says, because ``constraints`` holds ``ConstraintType``
members rather than the strings ``"primary_key"`` or ``"pk"`` that a
careless caller could otherwise substitute.

The same file does not apply this consistently. ``BusinessRule.rule_type``
is a bare ``str`` with a comment naming its actual closed set,
``# "format", "range", "dependency", "pattern"``; ``Relationship.relationship_type``
is the same, ``# "one_to_one", "one_to_many", "many_to_many"``; and
``PIIColumn.category`` is a ``str`` populated from the ten keys of
``PII_NAME_PATTERNS`` in ``adaptation/schema_analyzer.py``
(``"email"``, ``"name"``, ``"phone"``, and so on). Every one of these is a
closed, known, comment-documented vocabulary in the same file that defines
``EntityType`` for exactly that purpose, and none of them is an ``Enum``. A
value of ``rule_type="pattern-ish"`` or ``category="unknown"`` is
accepted the same as a correct one; only the two constraint- and
entity-facing fields get the type-safety ``Enum`` provides. The parallel
case on the API side, plain ``str`` fields in ``api/models.py`` where a
worked example implies a fixed set of choices, is covered in
:doc:`pydantic`.

Async: where it helps and where it does not
---------------------------------------------------------

The engine's main methods are ``async def``, and it is worth knowing how little
that says by itself.

``SchemaAnalyzer.analyze_production_schema`` builds one ``_analyze_table``
coroutine per discovered table and runs them together:

.. code-block:: python

   tasks = [
       self._analyze_table(engine, inspector, table_name, metadata_only, schema)
       for table_name in table_names
   ]

   tables = await asyncio.gather(*tasks)

That looks concurrent and is not. The coroutines use a synchronous SQLAlchemy
``Engine``, and nothing inside them ever waits on something that lets go of the
event loop. Each one runs from start to finish before the next begins. The
Python documentation describes the consequence in the "Running Blocking Code"
section of `Developing with asyncio`_: a blocking call delays every other task
that shares the loop.

There are two ways out of that, and the project uses both. When deploy writes its
files, it hands the blocking part to a thread and awaits the result:

.. code-block:: python

   # A thread, because writing many files would otherwise stall the event loop.
   await asyncio.get_running_loop().run_in_executor(None, _write_all, targets)

And the API, where a blocked loop would keep other callers waiting, does not run
the analyzer on its loop at all. Its handlers are plain functions, which FastAPI
runs in threads; each one calls ``asyncio.run(...)`` there. See :doc:`fastapi`.

The CLI has nothing else to do while it waits. ``cli/analyze.py``,
``cli/deploy.py``, and ``cli/demo.py`` call into the engine with
``asyncio.run(...)``, and the rest of the CLI, argument parsing, Rich output,
file saving, is ordinary synchronous Python.

The standard library first
------------------------------

The CLI entry point, ``cli/main.py``, is built on ``argparse`` from the
standard library. ``typer`` is not a dependency of this project; every
subcommand is registered by hand through ``argparse.ArgumentParser.add_subparsers``,
one ``add_subparser(subparsers)`` function per module
(``analyze``, ``deploy``, ``validate``, ``demo``), each returning
the ``argparse.ArgumentParser`` it configured:

.. code-block:: python

   def build_parser() -> argparse.ArgumentParser:
       # Imported lazily so that `tdw --version` stays fast and side-effect free.
       from . import analyze, deploy, demo, validate

       parser = argparse.ArgumentParser(
           prog=PROG_NAME,
           description="Test Data Workbench - schema-adaptive test data generator. "
           "Point it at a database, get realistic relational test data back.",
       )
       ...
       subparsers = parser.add_subparsers(dest="command", metavar="command")
       analyze.add_subparser(subparsers)
       ...

Each subcommand module wires its own arguments the same way;
``cli/analyze.py`` is representative, adding a positional ``connection``, a
``--format`` choice among ``table``/``json``/``summary``, an ``--output``
path, a ``--metadata-only`` flag and a ``--schema`` name, then binding the
subcommand to a
handler with ``parser.set_defaults(func=_run)``. Subcommand modules are
imported inside ``build_parser()`` rather than at module load time. That keeps
importing ``cli/main.py`` cheap, but not running it: ``build_parser()`` imports
all four modules, also for ``tdw --version``, so the comment in the code
promises more than it delivers. Rich (see
:doc:`rich`) sits on top of this for output, tables, panels, and progress
spinners, but it plays no part in defining or parsing arguments; that is
``argparse`` end to end. It mirrors the project's broader dependency
discipline described in :doc:`index`: reach for the standard library before
adding a dependency, and a CLI parser is squarely inside what ``argparse``
already does well.

Version floor: 3.10, and what depends on it
------------------------------------------------

``pyproject.toml`` declares ``requires-python = ">=3.10"``, with classifiers
for 3.10, 3.11, and 3.12, and the CI matrix in :doc:`../reference/testing`
runs all three, on both Ubuntu and Windows.

Nothing in this codebase's own source actually requires 3.10. Two syntax
features shipped in that release: the ``match``/``case`` statement (PEP
634) and the ``X | Y`` union syntax in annotations (PEP 604). Neither
appears anywhere under ``src/``; there is no ``match`` statement in the
project, and every union type is written the older way, ``Optional[int]``. Nothing else in 3.10 changes what syntax is legal
either; the release's other headline items, better ``SyntaxError`` and
``NameError`` messages ("did you forget parentheses around the
comprehension target?", "did you mean: ..."), and parenthesized ``with``
statements spanning multiple lines, are interpreter and grammar
conveniences a codebase benefits from just by running on 3.10, not features
its own code has to opt into. So the floor is a deployment-target choice
more than a language-feature requirement: 3.10 is old enough to be widely
available and new enough to still receive attention, and the project simply
has not needed anything past it.

Sharp edges and limits
-------------------------

No static type checker runs anywhere in this project. There is no mypy,
pyright, or ruff step in ``.github/workflows/ci.yml``, and no
``[tool.mypy]`` or equivalent configuration in ``pyproject.toml``. The only
things that ever read these annotations are ``sphinx.ext.autodoc``, for
documentation, and Pydantic, at the one boundary described above. Everywhere
else, "the code is type-hinted" describes intent and readability, not a
verified property; ``register_generator``'s ``dependencies: List[str] = None``
is a live example of an annotation and its own default disagreeing, in code
that ships and runs correctly regardless.

Closed vocabularies are only sometimes closed. ``EntityType`` and
``ConstraintType`` are real ``Enum`` classes; ``BusinessRule.rule_type``,
``Relationship.relationship_type``, and ``PIIColumn.category`` are bare
``str`` fields with the same kind of fixed, comment-documented set of
values, in the same ``core/models.py`` file, and accept anything.

Dataclasses carry no construction-time validation of their own.
``Column(name=123, data_type=None)`` builds without complaint; a
``dataclass``'s generated ``__init__`` assigns whatever it is given and
never consults the annotations, the same erasure that motivates Pydantic at
the API boundary in the first place (see :doc:`pydantic`) applies with
equal force here, just without Pydantic sitting in front of it to catch
anything.

Several fields are typed ``Dict[str, Any]`` and stop there:
``SchemaInfo.analysis_metadata``, ``GeneratorConfig.generation_rules``,
``ScenarioConfig.constraints``, ``DemoScenario.demo_data``. The annotation
confirms the outer container and says nothing about what is inside it; a
reader has to go find where each one is populated to know its actual shape.

Broad ``except Exception`` handlers are common in this project, because one
table that causes trouble must not stop the others. The cost is real: a bug in
the tool and an expected failure get caught by the same line. What keeps that
acceptable is that the result is reported. A table that cannot be read is named,
a generator that raises is listed with its message, and a failed connection
becomes an error with an exit code. The exceptions are the row count and the
pattern sampling, which are left out without a message when they fail.

One method in ``core/defensive_manager.py`` does not do what its name promises.
``DefensiveGeneratorManager._with_timeout`` takes a ``timeout_seconds``
parameter, but contains no timer, thread, or signal; it calls the function and
waits. A hung generator would not be cut off after thirty seconds. The comments in
the method say so, and nothing in the pipeline uses the class.

Learn more resources
-----------------------

**Official documentation**

- `PEP 483 <https://peps.python.org/pep-0483/>`_: "The Theory of Type
  Hints," the gradual-typing theory this page's "idea underneath" section
  names.
- `PEP 484 <https://peps.python.org/pep-0484/>`_: "Type Hints," the
  specification that made annotations erased-at-runtime by design, and the
  same PEP :doc:`pydantic` cites for the boundary Pydantic enforces instead.
- `src layout vs flat layout <https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/>`_:
  the Python Packaging User Guide's own explanation of the failure mode the
  src layout closes off.
- `dataclasses <https://docs.python.org/3/library/dataclasses.html>`_: the
  standard-library module behind every internal model in ``core/models.py``.
- `enum <https://docs.python.org/3/library/enum.html>`_: the module behind
  ``EntityType`` and ``ConstraintType``.
- `argparse <https://docs.python.org/3/library/argparse.html>`_: the module
  ``cli/main.py`` is built on.
- `asyncio - Coroutines and Tasks <https://docs.python.org/3/library/asyncio-task.html>`_:
  documents ``asyncio.gather``, used in ``schema_analyzer.py``.
- `Developing with asyncio`_: the "Running Blocking Code" section documents
  the pitfall described above, and the ``run_in_executor`` call that
  ``rapid_deployment.py`` uses to avoid it.
- `PEP 604 <https://peps.python.org/pep-0604/>`_: the ``X | Y`` union
  syntax that shipped in 3.10 and that this codebase does not use anywhere.
- `PEP 634 <https://peps.python.org/pep-0634/>`_: the ``match``/``case``
  statement specification, the other 3.10 syntax feature absent from this
  codebase.
- `What's New In Python 3.10 <https://docs.python.org/3/whatsnew/3.10.html>`_:
  the full list of what the version floor actually adds, syntax and
  otherwise.

.. _Developing with asyncio: https://docs.python.org/3/library/asyncio-dev.html

**Tutorials and blogs**

- `Using mypy with an existing codebase <https://mypy.readthedocs.io/en/stable/existing_code.html>`_:
  mypy's own guide to the path this project would take if it ever added the
  static checker described in `Sharp edges and limits`_.
- `Speeding Up Python with Concurrency, Parallelism, and asyncio <https://testdriven.io/blog/concurrency-parallelism-asyncio/>`_:
  a walkthrough of the concurrency-versus-parallelism distinction this
  page's async section relies on.
- `Python 3.10: What's New <https://testdriven.io/blog/python310/>`_: an
  accessible tour of the match statement and the other 3.10 features this
  codebase does not use.

**Videos**

- `Łukasz Langa - Thinking In Coroutines - PyCon 2016 <https://www.youtube.com/watch?v=l4Nn-y9ktd4>`_
  (PyCon 2016): a talk on how coroutines and the event loop actually behave
  underneath ``async``/``await``, the model this page's async section
  depends on.
