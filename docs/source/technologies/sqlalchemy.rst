==========
SQLAlchemy
==========

SQLAlchemy is how Test Data Workbench finds out what is actually in a
database it has never seen before. Nothing else in the pipeline has an
opinion about schema until SQLAlchemy's reflection reports one back.

Why SQLAlchemy
--------------

The tool's entire premise is that it does not know your schema ahead of
time: point it at a connection string, and it has to discover tables,
columns, types, primary keys, and foreign keys on its own, across whatever
database engine is on the other end. Hand writing that discovery per
database dialect is not a reasonable ask, and getting it wrong quietly
(missing a foreign key, misreading a type) would corrupt everything
downstream that depends on the discovery being correct.

SQLAlchemy solves exactly this. Its Core layer and reflection ``Inspector``
give one consistent API for reading a database's own structure back,
whether that database is the SQLite file ``tdw demo`` builds for you or a
production PostgreSQL instance. It is listed as a direct dependency in
``pyproject.toml`` (``sqlalchemy>=2.0.23``), not an optional one, and it is
imported in exactly one file of the package,
``src/test_data_workbench/adaptation/schema_analyzer.py``. Once that file
has done its job, nothing downstream needs SQLAlchemy again.

The idea underneath
-------------------

Relational data and Python objects do not fit together naturally. The
mismatch is usually described along three axes:

- **Identity.** A row's identity in a relational database is its primary
  key value, nothing more. Two separate queries for the same row can hand
  back two distinct Python objects with no relationship to each other,
  unless something keeps track of which object already represents which
  row.
- **Navigation.** A relational database has no pointers. Getting from an
  order to the user who placed it means a join or a second query keyed by
  a foreign key value, not attribute access. Anything that makes
  ``order.user`` behave like a normal object reference is doing work the
  relational model does not provide for free.
- **Lifetime.** An in-memory object's lifetime is scoped to the process
  that created it. A row persists independently of any object representing
  it, and something else in the source database can change the row while
  your object still holds a value that is now stale.

Martin Fowler names two patterns in *Patterns of Enterprise Application
Architecture* that address these gaps, and SQLAlchemy's ORM implements both:
the **Identity Map**, which keeps one Python object per row identity within
a session so that two queries for the same primary key return the same
object, and the **Unit of Work**, which tracks every pending insert, update,
and delete and flushes them together as one coordinated batch rather than as
they happen.

This project uses neither. It never opens a ``Session``, never declares a
mapped class, and never writes a row back through SQLAlchemy at all, so
there is no object identity to keep consistent and no pending write to
batch. Once ``Inspector`` methods return, the result is translated straight
into this project's own plain dataclasses, ``Table``, ``Column``, ``ForeignKey`` and
``Relationship`` in ``src/test_data_workbench/core/models.py``, which know
nothing about SQLAlchemy.

What this project actually leans on is the other half of the idea:
**reflection**, treating a database's own catalog (the system tables or
views where it describes its own structure, such as PostgreSQL's
``information_schema`` and ``pg_catalog``, or SQLite's ``sqlite_master``) as
a machine-readable source of truth, rather than declaring a schema in
Python and hoping it matches reality. This project's own test suite makes
that catalog boundary concrete: ``tests/test_metadata_only.py`` captures
every SQL statement issued during an analysis and explicitly excludes
lookups against ``sqlite_master`` and ``sqlite_temp_master`` from the "did
this read table data" check, because those are catalog reads describing
structure, not row reads.

How it fits this project
------------------------

SQLAlchemy's job begins and ends inside
``SchemaAnalyzer.analyze_production_schema``, in
``src/test_data_workbench/adaptation/schema_analyzer.py``. That one method
builds the engine, builds the inspector, and turns the result into a
``SchemaInfo`` made entirely of this project's own dataclasses. Everything
downstream, the ``GeneratorFactory`` in
``src/test_data_workbench/adaptation/generator_factory.py``, entity
classification, dependency ordering, and code emission, operates purely on
those dataclasses and imports no SQLAlchemy at all. Structure comes in from
SQLAlchemy at the front of the pipeline and nothing further back ever
touches it again.

Core and the Inspector, not the ORM
-----------------------------------

The analyzer uses SQLAlchemy Core and its reflection ``Inspector``, never
the ORM:

.. code-block:: python

   engine = sa.create_engine(url, pool_pre_ping=True, **options)
   inspector = inspect(engine)
   ...
   table_names = [name for name in inspector.get_table_names(schema=schema) if name not in left_out]

There is no ``declarative_base()``, no mapped class, no ``Session``
anywhere in this file, which is the correct choice for what it is doing:
the ORM maps *known* Python classes onto tables declared ahead of time, and
this project has nothing to declare ahead of time. Every ``Inspector`` call
returns plain lists and dicts, which ``_analyze_table`` translates directly into
this project's own dataclasses:

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Inspector call
     - What it becomes
   * - ``get_table_names``
     - The starting table list.
   * - ``get_columns``
     - One ``Column`` per entry: name, declared type, nullability, default,
       whether the database computes it, and whether it is a ``GENERATED
       ALWAYS`` identity.
   * - ``get_pk_constraint``
     - Marks the key columns with ``ConstraintType.PRIMARY_KEY``.
   * - ``get_foreign_keys``
     - One ``ForeignKey`` per constraint, with all its columns, in
       ``Table.foreign_key_sets``. A ``Relationship`` for each is derived from
       that for ordering and display.
   * - ``get_unique_constraints``, ``get_indexes``
     - ``Table.unique_sets``. Unique indexes count as constraints, partial ones
       and those on ``lower()`` or ``upper()`` included. Other expressions become
       a note.
   * - ``get_check_constraints``
     - Only their number, so that deploy can say that they are not taken into
       account.

Where the Inspector is not enough
---------------------------------

A few things are read from the catalog with plain SQL. In PostgreSQL,
``pg_class`` says which tables are partitions, and ``pg_constraint`` shows
exclusion constraints and the ``CHECK`` rules of domains. In SQLite,
``sqlite_master`` shows which tables are virtual, and the index pragmas are used
instead of ``get_indexes``, because SQLAlchemy overlooks some of SQLite's unique
constraints and all of its expression indexes. SQLite also ignores case in names,
so foreign keys are respelled to match their target.

Partitions and virtual tables, with the tables behind them, are left out. What
cannot be followed goes into ``Table.notes``, which deploy prints.

From types to families
----------------------

Reflected types are objects: ``VARCHAR(50)`` comes back as a type with a
``length``, ``NUMERIC(10, 2)`` with a ``precision`` and ``scale``, an enum with
its list of values. ``_column_of_type`` copies those details to the ``Column``
and records which family the type belongs to, using SQLAlchemy's own class
hierarchy:

.. code-block:: python

   for kind, types in (
       ("uuid", sa.Uuid), ("json", sa.JSON), ("boolean", sa.Boolean), ("integer", sa.Integer),
       ("float", sa.Float), ("numeric", sa.Numeric), ("datetime", sa.DateTime), ("date", sa.Date),
       ("time", sa.Time), ("interval", sa.Interval), ("string", sa.String), ("binary", sa.LargeBinary),
   ):
       if isinstance(declared, types):
           column.kind = kind
           return column
   column.kind = kind_of(column)
   return column

The last lines cover types that only one database has, such as PostgreSQL's
``INET``; those are recognized by their declared name. PostgreSQL domains and
types that SQLAlchemy does not know are looked up in the catalog, ``pg_attribute``
and ``pg_type``, because the inspector loses their length or name.

Connection pooling and ``pool_pre_ping``
----------------------------------------

``pool_pre_ping=True`` asks SQLAlchemy to
test every pooled connection with a lightweight probe immediately before
handing it to the caller, rather than handing back whatever connection is
next in the pool and finding out it is dead only when a real query fails on
it.

The failure mode this guards against is ordinary and easy to hit: a
connection can go stale while sitting idle in the pool, because the
database restarted, a firewall or load balancer closed an idle connection
underneath it, or the server enforced its own idle timeout. Without
``pool_pre_ping``, the first sign of trouble is a driver-level error such as
"server closed the connection unexpectedly" surfacing on whatever query
happened to draw the dead connection, which looks like a query problem when
it is really a pool-hygiene problem. With it, SQLAlchemy discards the dead
connection and opens a fresh one transparently, at the cost of one small
probe per checkout.

For a tool whose first move against an unfamiliar database is "connect and
reflect," that small cost is worth it: a connection string that is wrong
should fail loudly and immediately, but a connection that was fine a moment
ago and has since gone stale should not be mistaken for the same thing.

The engine and its pool live for one analysis. A ``finally`` block disposes of
them, whether the analysis succeeded or not, so that a long-running API server
does not collect open connections.

Which queries touch your rows
------------------------------------------------

Two methods in the analyzer read table data. ``_count_rows`` counts the rows of
each table:

.. code-block:: python

   if engine.dialect.name == "postgresql":
       estimate = conn.execute(
           sa.text("SELECT reltuples FROM pg_class WHERE oid = to_regclass(:name)"),
           {"name": engine.dialect.identifier_preparer.format_table(table)},
       ).scalar()
       if estimate is not None and estimate > 10_000:
           return int(estimate)
   return conn.execute(sa.select(sa.func.count()).select_from(table)).scalar()

Counting reads the whole table, so for a large table in PostgreSQL the
database's own estimate is used instead. ``_detect_business_rules`` reads up to
100 rows from each of the first five tables; :doc:`pandas` describes what it does
with them.

Table and column names are never pasted into SQL. They go in as ``sa.table`` and
``sa.column`` objects, which SQLAlchemy quotes for the database at hand, or as
bound parameters.

``metadata_only=True`` (``--metadata-only`` in the CLI, see
:doc:`../reference/cli` and :doc:`../concepts/privacy`) skips both methods.
``row_count`` is then ``None``, deliberately distinct from ``0``, since ``None``
means "not counted" and ``0`` would claim to know the table is empty. This is
not just a docstring's promise: ``tests/test_metadata_only.py`` attaches a
SQLAlchemy ``before_cursor_execute`` event listener across every engine created
during a run and asserts that no captured ``SELECT`` touches the analyzed tables.

PII column flagging still runs in that mode. ``classify_column_pii`` takes a
column name and matches it against ``PII_NAME_PATTERNS``. It never receives a
connection, so there is nothing to skip.

Foreign keys as a dependency graph
----------------------------------

Foreign keys discovered during reflection describe a directed graph:
table A depends on table B if a row in A references a row in B. Generating
data in a valid order (parents before the children that reference them) is
a correctness property, not a nicety. ``GeneratorFactory.sort_by_dependencies``
is the one place that decides it. The deploy, the constraint check, the API and
the generated ``generate.py`` all use its result:

.. code-block:: python

   ordered = []
   ready = [position[name] for name, parents in pending.items() if not parents]
   heapq.heapify(ready)
   left = dict.fromkeys(position)
   while left:
       if ready:
           name = tables[heapq.heappop(ready)].name
       else:
           name = _where_to_break(pending, next(iter(left)), left)
       if name not in left:
           continue
       del left[name]
       pending[name] = {}
       ordered.append(tables[position[name]])
       for child in children[name]:
           if child in left and pending[child].pop(name, None) is not None and not pending[child]:
               heapq.heappush(ready, position[child])
   return ordered

This is a topological sort in the manner of Kahn's algorithm. ``pending`` holds,
for each table, the parents not yet placed, and whether the reference to each is
required. A table is ready when none are left, and the heap keeps ready tables in
their original order. Nothing recurses, so a chain of thousands of tables cannot
exceed Python's recursion limit.

When nothing is ready, the remaining tables are caught in or behind a cycle.
``_where_to_break`` follows parents until it finds the cycle, and picks a table
without required references, in the cycle if it can. If every table left has
one, it takes a table of the cycle anyway. A self-referential foreign key,
such as ``categories.parent_id -> categories.id``, is left out of the sort
altogether, and the generated code fills the column from earlier rows of the same
table.

Drivers and the DB-API layer: psycopg2
--------------------------------------

SQLAlchemy Core builds SQL, manages the connection pool, and coordinates
transactions, but it does not speak PostgreSQL's or SQLite's wire protocol
itself. That work is delegated to a driver module, and every driver
SQLAlchemy talks to implements `PEP 249
<https://peps.python.org/pep-0249/>`_, the Python Database API
Specification: a ``connect()`` function, a ``Connection`` object, a
``Cursor`` with ``execute()`` and the fetch methods.

For a ``postgresql://`` connection string, the driver depends on the version of
SQLAlchemy: `psycopg2 <https://www.psycopg.org/docs/>`_ up to 2.0, and psycopg 3
from 2.1. The analyzer settles it by turning the plain form into
``postgresql+psycopg2://``, the driver that the ``postgres`` extra installs. To
use another one, name it in the URL. Nothing in
``src/`` imports ``psycopg2`` directly, and it does not need to: SQLAlchemy
loads it by name when a Postgres engine is created, the same way any DBAPI
driver is loaded for its matching dialect. ``psycopg2-binary`` is listed in
``pyproject.toml`` only under ``[project.optional-dependencies]`` as the
``postgres`` extra, not in the base ``dependencies`` list, so a plain
install gets you SQLAlchemy and SQLite support (``sqlite3`` ships in the
Python standard library, no driver install needed there) but not Postgres
support until you install ``test-data-workbench[postgres]`` as well.

Sharp edges and limits
----------------------

**A cycle of required references cannot be filled.** If A must reference B and B
must reference A, neither can have the first row. The sort still ends with a
defined order, and both the constraint check and ``generate.py`` report that the
tables got no rows. A cycle with a nullable reference works: the table holding it
comes first, with that reference empty. It stays empty; filling it in afterwards
is not attempted.

**Per-table reflection failures are named, not explained.** ``_analyze_table``
returns ``None`` for a table it cannot describe, for example because of missing
permissions. The name goes into ``analysis_metadata["skipped_tables"]``, and the
CLI prints it. The reason is not recorded.

**Reflection runs one table after the other.** The tables are passed to
``asyncio.gather``, but the drivers are synchronous, so nothing overlaps. A schema
with hundreds of tables on a distant server takes the sum of all its queries. See
:doc:`python`.

**Postgres support is checked when you connect, not at install time.**
``psycopg2-binary`` is an optional extra. Without it, a ``postgresql://`` URL
fails with a message that names the missing driver and the command that installs
it.

Learn more resources
--------------------

Official documentation
~~~~~~~~~~~~~~~~~~~~~~

- `SQLAlchemy 2.0 Unified Tutorial
  <https://docs.sqlalchemy.org/en/20/tutorial/index.html>`_: the starting
  point for Core concepts (engines, connections, reflection) at the 2.x
  API level this project pins.
- `Reflecting Database Objects
  <https://docs.sqlalchemy.org/en/20/core/reflection.html>`_: the
  reflection API ``SchemaAnalyzer`` is built on.
- `Runtime Inspection API
  <https://docs.sqlalchemy.org/en/20/core/inspection.html>`_: the
  ``Inspector`` interface behind the methods this project calls.
- `Connection Pooling
  <https://docs.sqlalchemy.org/en/20/core/pooling.html>`_: the pooling
  model ``create_engine`` sits on, including what ``pool_pre_ping`` does.
- `Dealing with Disconnects
  <https://docs.sqlalchemy.org/en/20/faq/connections.html>`_: the FAQ
  chapter walking through the stale-connection failure mode
  ``pool_pre_ping`` exists to guard against.
- `ORM Session Basics
  <https://docs.sqlalchemy.org/en/20/orm/session_basics.html>`_: the
  ``Session`` object that implements the identity map and unit of work
  patterns this project deliberately does not use.
- `PostgreSQL dialect: psycopg2
  <https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#module-sqlalchemy.dialects.postgresql.psycopg2>`_:
  what SQLAlchemy's PostgreSQL dialect expects from the psycopg2 driver.
- `Psycopg2 documentation <https://www.psycopg.org/docs/>`_: the driver's
  own documentation, relevant once the project's optional ``postgres``
  extra is installed.
- `PEP 249, Python Database API Specification v2.0
  <https://peps.python.org/pep-0249/>`_: the interface every DBAPI driver
  SQLAlchemy loads, including psycopg2, implements.

Tutorials and blogs
~~~~~~~~~~~~~~~~~~~

- `Martin Fowler, Identity Map
  <https://martinfowler.com/eaaCatalog/identityMap.html>`_: the pattern
  from *Patterns of Enterprise Application Architecture* that SQLAlchemy's
  ``Session`` implements and this project has no use for, since it never
  maps a row to an object.
- `Martin Fowler, Unit of Work
  <https://martinfowler.com/eaaCatalog/unitOfWork.html>`_: the companion
  pattern for batching and flushing writes together, same book, same
  reason this project does not need it.
- `Talk Python to Me, episode 344, "SQLAlchemy 2.0"
  <https://talkpython.fm/episodes/show/344/sqlalchemy-2.0>`_: an
  interview-format walkthrough of what changed in the 2.0 API line this
  project's ``sqlalchemy>=2.0.23`` pin targets.
- `SQLAlchemy Library <https://www.sqlalchemy.org/library.html>`_: the
  project's own curated index of talks, deep-dives, and community
  writing, useful once you know which sub-topic you want more of.

Videos
~~~~~~

- `"SQLAlchemy 2.0 - The One-Point-Four-Ening 2021" by Mike Bayer, Six
  Feet Up <https://www.youtube.com/watch?v=1Va493SMTcY>`_: SQLAlchemy's
  creator on the 1.4-to-2.0 API transition, direct context for why the
  Core API used in this project looks the way it does.
