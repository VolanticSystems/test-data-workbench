=======
Uvicorn
=======

Why Uvicorn
-----------

``src/test_data_workbench/api/main.py`` builds a ``FastAPI`` instance called
``app``. That object is a callable that turns an ASGI ``scope``, ``receive``,
``send`` triple into a response. Constructing it does not open a network socket
or read any HTTP. Something else has to accept TCP connections from the operating
system and drive the object through its protocol. In this codebase that is
Uvicorn's only job.

``uvicorn`` is a plain dependency in ``pyproject.toml``, ``uvicorn>=0.24.0``
under ``[project]`` ``dependencies``, not under
``[project.optional-dependencies]``. ``import uvicorn`` appears in only one
file of the package: ``api/main.py``. The CLI, the schema analyzer, the generator
factory and the rest of the engine do not use Uvicorn. It belongs to the optional
HTTP interface (see :doc:`fastapi`).

The idea underneath
--------------------

For a long time, the standard way for a Python web server to hand a request
to a Python web application was **WSGI**, defined in `PEP 3333
<https://peps.python.org/pep-3333/>`_. WSGI's whole contract is a single
synchronous callable: ``application(environ, start_response)``. The server
calls it, the application computes a response and calls ``start_response``,
and the call returns. As a consequence, the worker (thread or process) running
that call is occupied for its full duration. A WSGI worker cannot set a request
aside while it waits on the network and serve another. Serving many slow,
long-lived or concurrent connections therefore takes many workers, one per
in-flight request.

**ASGI**, the Asynchronous Server Gateway Interface, is the async successor
to that contract. Its specification lives at `asgi.readthedocs.io
<https://asgi.readthedocs.io/en/latest/specs/main.html>`_. Instead of one
synchronous function call, an ASGI application is an async callable,
``application(scope, receive, send)``, that a server drives on an **event
loop**. The application can ``await`` at any point where it is waiting on
something, such as a database round trip, a downstream HTTP call or another
message from the client. It hands control back to the loop while it waits, so the
worker is free for other requests.

The work is divided like this:

- The framework (FastAPI, via Starlette, in this project) defines what
  the application does: which routes exist, how a request is validated, what
  a response looks like. It is the ``scope``/``receive``/``send`` callable.
- The server (Uvicorn) owns everything below that: it opens the listening
  socket, accepts TCP connections, parses raw bytes into HTTP requests, and
  runs the event loop that decides which suspended coroutine resumes next.
- ASGI is the contract between them. It is why the same ``app`` object in
  ``api/main.py`` could, in principle, run under Uvicorn or under a different
  ASGI server (Daphne and Hypercorn are two others) without the framework or the
  application code changing.

An event loop is a scheduler running on one thread. It keeps a
list of coroutines that are ready to run right now and a set of pending
operations (socket reads, socket writes, timers) it is waiting on the
operating system to report as ready. Its cycle is: run a ready coroutine
until it hits an ``await`` on something not yet available, park it, move to
the next ready coroutine, and when the operating system reports that a
socket a parked coroutine was waiting on is now readable or writable, mark
that coroutine ready again. Many connections can be "in flight" on a single
thread this way because at any instant most of them are waiting on the network,
and a waiting coroutine does not occupy the thread.

This is why async concurrency helps **I/O-bound** work and does nothing for
**CPU-bound** work. A coroutine that is waiting on I/O frees the loop to serve
other requests during that wait. A coroutine that is computing, running Python
bytecode, cannot be
interleaved with anything else on that same loop: CPython's global
interpreter lock permits only one thread to execute Python bytecode at a
time regardless of how many coroutines exist, and the coroutine currently
running holds the loop's single thread until it finishes or reaches an
``await`` that suspends it. A blocking call inside an ``async def`` function
behaves the same way: writing ``async def`` does not make it yield control. See
`Sharp edges and limits`_ for how this project deals with that.

How it fits this project
-------------------------

In this codebase Uvicorn is used only by the ``main()`` function at the bottom of
``api/main.py``. There is no ``tdw serve`` subcommand and no console-script entry
for the API in ``pyproject.toml``'s ``[project.scripts]``. The ``tdw`` CLI is the
primary interface, and a person or a script starts the HTTP server separately
(see :doc:`fastapi` for why the API exists and how its routers are organised).

Starting the server
~~~~~~~~~~~~~~~~~~~~

``python -m test_data_workbench.api.main`` calls that function. It parses its
options, checks the address, and hands over to Uvicorn:

.. code-block:: python

   parser = argparse.ArgumentParser(description="Run Test Data Workbench API")
   parser.add_argument("--host", default="127.0.0.1", help="Address to listen on")
   parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
   parser.add_argument("--reload", action="store_true", help="Restart when the code changes")
   parser.add_argument("--log-level", default="info", help="Log level")
   parser.add_argument("--allow-remote", action="store_true",
                       help="Permit an address that other machines can reach. There is no authentication")
   args = parser.parse_args(argv)
   ...
   uvicorn.run(
       "test_data_workbench.api.main:app",
       host=args.host,
       port=args.port,
       reload=args.reload,
       log_level=args.log_level,
   )

``--port`` and ``--log-level`` have the same defaults as Uvicorn itself. The
other options are described below.

Host and port binding
~~~~~~~~~~~~~~~~~~~~~~

``--host`` defaults to ``127.0.0.1``: loopback only, reachable only from the same
machine. The API has no authentication, so any other address needs a second
option, ``--allow-remote``. Without it the command stops:

.. code-block:: text

   error: 0.0.0.0 can be reached from other machines, and this API has no
   authentication. Add --allow-remote if that is intended, and set
   TDW_ALLOWED_HOSTS to the names it may be reached by.

The application also refuses requests that are not addressed to a host name it
knows; :doc:`fastapi` covers that side.

Reload for development
~~~~~~~~~~~~~~~~~~~~~~~

``--reload`` is ``action="store_true"``, so it defaults to ``False``: an
operator has to ask for it. When set, it is passed straight through as
``reload=args.reload``. Uvicorn's reloader watches the source tree for file
changes and restarts the server process when it sees one. That makes local
iteration fast. It must not run in a deployed service: a request that arrives
during a restart is dropped, the watcher uses CPU and memory for no runtime
benefit, and reload mode cannot be combined with more than one worker process
(see `Sharp edges and limits`_). Nothing in ``main.py`` prevents ``--reload`` from
being passed in a context that looks like production.

FastAPI defines the application, Uvicorn serves it
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

FastAPI is not a server. Many people meet both at once in a single
``uvicorn main:app`` command, but this project's test suite uses the application
without the server. From ``tests/test_api.py``:

.. code-block:: python

   from test_data_workbench.api.main import app

   @pytest.fixture
   def client():
       """Create a test client for the FastAPI app."""
       with TestClient(app, base_url="http://localhost") as c:
           yield c

The fixture hands ``app`` directly to Starlette's ``TestClient``. It needs no
``uvicorn`` and opens no socket. That works because ``app`` is an ASGI-callable
Python object once FastAPI has built it, and ``TestClient`` drives it in-process
with no network involved. Uvicorn is needed only when something has to be
reachable over a TCP connection, which is what the code in
`Starting the server`_ is for.

Sharp edges and limits
-----------------------

The project installs Uvicorn without its "standard" extra. ``pyproject.toml``
requires ``uvicorn>=0.24.0`` with no extra; there is no
``uvicorn[standard]`` anywhere in this project. That extra is what pulls in
``uvloop`` (a faster event-loop implementation) and ``httptools`` (a faster
HTTP/1.1 parser). Uvicorn's own event-loop and HTTP-implementation settings
both default to ``auto``, which means "use the fast one if it's installed,
otherwise fall back," and here it always falls back: to Python's built-in
``asyncio`` event loop, and to Uvicorn's bundled pure-Python ``h11`` HTTP
parser. The server works correctly either way. The tradeoff is less throughput
and higher latency under heavy concurrent load than the ``[standard]`` extra
would give, in exchange for fewer compiled dependencies to install. The API is
secondary to the CLI in this project (see :doc:`fastapi`), so the project accepts
that tradeoff.

Reload must not run in production, and nothing here enforces that.
``--reload`` defaults off, but it is a bare flag with no environment check
around it (see `Reload for development`_). Beyond the dropped-request and
overhead concerns, reload mode and multi-worker mode are mutually exclusive
in Uvicorn: a reload-enabled process cannot also run more than one worker.
Passing ``--reload`` to a deployed instance must be prevented operationally;
the code does not do so.

One process here is one event loop on one core. The start command has no
``--workers`` option, and ``uvicorn.run()`` is called with no ``workers=``
argument either. Everything `The idea
underneath`_ says about overlapping I/O waits happens inside that one
process; it adds no CPU parallelism. A deployment that needs more than one
core needs an explicit multi-process setup, Uvicorn's own ``--workers``, or a
process manager running several Uvicorn processes, that this dev-runner does
not provide. The API's remembered analyses are kept in the memory of one process,
so several would not share them.

The address check belongs to the start command. Running ``uvicorn
test_data_workbench.api.main:app --host 0.0.0.0`` yourself bypasses it. The host
name check is part of the application and stays in force.

IPv6 loopback needs an extra allow-list entry. ``--host ::1`` starts, and a
request addressed to ``[::1]`` is accepted. Older versions of Starlette cut the
host at its first colon, so the list of allowed hosts also contains ``[``, which
matches any IPv6 address. That is safe, since an address, unlike a name, cannot
be pointed at your machine by someone else.

Blocking work would stall the loop, so it does not run there. The schema
analyzer uses synchronous database drivers. The endpoints that call it are plain
``def`` functions, which FastAPI runs in a thread pool, so a slow database
occupies one thread and not the event loop. :doc:`fastapi` has the details.

The dev-runner passes an import string to Uvicorn in place of the app object. Uvicorn
imports ``test_data_workbench.api.main:app`` itself, which is what lets
``--reload`` start a fresh process. The string has to name the installed
package, and nothing checks it until the server starts, so ``tests/test_api.py``
resolves it the same way Uvicorn does.

Further reading
---------------

Official documentation
~~~~~~~~~~~~~~~~~~~~~~~

- `Uvicorn <https://uvicorn.dev/>`_: the project's own description of itself
  as an ASGI server, and where the CLI-vs-``uvicorn.run()`` split described in
  `Starting the server`_ comes from.
- `Settings <https://uvicorn.dev/settings/>`_: the full reference for
  ``--host``, ``--port``, ``--reload``, ``--workers``, ``--log-level``,
  ``--loop``, and ``--http``, all named on this page.
- `ASGI <https://uvicorn.dev/concepts/asgi/>`_: Uvicorn's own explanation of
  the ASGI callable and why it exists, background for `The idea underneath`_.
- `Event Loop <https://uvicorn.dev/concepts/event-loop/>`_: how ``--loop
  auto`` chooses between ``uvloop`` and ``asyncio``, the mechanism behind
  the tradeoff described in `Sharp edges and limits`_.
- `Deployment <https://uvicorn.dev/deployment/>`_: Uvicorn's own "reload for
  local development, a process manager for production" guidance, and the
  ``--workers`` flag referenced in `Sharp edges and limits`_.
- `Server Workers - Uvicorn with Workers
  <https://fastapi.tiangolo.com/deployment/server-workers/>`_: FastAPI's own
  explanation of why a single Uvicorn process is limited to one core, and how
  a deployment typically runs more than one.
- `The ASGI specification
  <https://asgi.readthedocs.io/en/latest/specs/main.html>`_: the protocol
  itself, defining the ``scope``/``receive``/``send`` callable named in `The
  idea underneath`_.
- `PEP 3333 <https://peps.python.org/pep-3333/>`_: the WSGI specification,
  the synchronous predecessor ASGI was written to replace.

Tutorials and blogs
~~~~~~~~~~~~~~~~~~~~

- `how gunicorn + uvicorn + uvloop + httptools
  <https://github.com/Kludex/uvicorn/discussions/1143>`_: a maintainer
  discussion confirming that Uvicorn's ``"auto"`` loop and HTTP settings pick
  up ``uvloop`` and ``httptools`` automatically once installed, which is the
  mechanism behind the tradeoff in `Sharp edges and limits`_.

Videos
~~~~~~~

- `Demystifying AsyncIO: Building Your Own Event Loop in Python
  <https://www.youtube.com/watch?v=Ww2HBNpu98g>`_ (Arthur Pastel, EuroPython
  Conference): builds an event loop from first principles, the mechanics
  behind the description in `The idea underneath`_.
