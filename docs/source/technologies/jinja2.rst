======
Jinja2
======

Why Jinja2
==========

Test Data Workbench's entire value proposition, laid out in
:doc:`../concepts/design-principles`, is that it hands back readable, ownable
Python source for each table, not rows and not a configuration DSL. Something
has to turn a table's shape (its columns, types, keys, and relationships) into
working Python text, correctly, for however many tables a connected database
has. The class differs from table to table: some need bookkeeping for unique
columns, some refer to parent rows, some to themselves. Building that out of
manual string
concatenation or nested f-strings would mean re-deriving loop and conditional
logic in string form by hand, every time. A templating engine that already
understands loops, conditionals, and variable substitution over text is the
obvious fit, and Jinja2 is a mature, pure-Python, dependency-light choice for
it (``pyproject.toml`` pins ``jinja2>=3.1.2``), consistent with the short
dependency list described in :doc:`index`.

The idea underneath
====================

A template engine's job is to separate the fixed structure of an output
document from the variable data poured into it at render time. That
separation is usually described in a web context (a page skeleton plus the
values for one request), but the underlying idea does not care what kind of
text comes out the other end. Jinja2's own documentation is explicit that it
is a general text-templating engine, not an HTML-only one.

What this project does with that general idea is code generation: a program
that writes a program. That is a real, named tradeoff, not a free lunch. It
buys exactly what :doc:`../concepts/design-principles` calls inspectability,
correctability, and ownership: the output is an ordinary ``.py`` file a
person can read, fix, and keep, with no hidden runtime model standing behind
it. It costs synchronization: a rendered generator reflects the schema at the
moment ``tdw deploy`` ran and nothing after. Add a column to the live
database tomorrow and the generator file on disk does not know until someone
reruns generation. ``deploy`` refuses to overwrite existing files, so that a
rerun cannot destroy hand edits by accident; the usual way is to deploy into a new
directory and compare. The generated artifact is a snapshot, not a live view.

The alternative worth naming is building the output from an AST module
instead of text: constructing ``ast.FunctionDef`` and ``ast.Assign`` nodes
programmatically and unparsing or compiling them. That approach can never
produce syntactically invalid Python, because the tree is built from a typed
grammar rather than assembled character by character. But the "template" in
that world is Python code that builds Python objects; there is no separate,
readable shape of the target class to glance at, only code you would have to
run to see what it produces. String templating is a reasonable choice here
specifically because the project's own stated bar is that the *template*, not
only its output, stays close to ordinary readable Python. A Jinja2 template
that is mostly literal Python text with a scattering of ``{{ }}`` and
``{% %}`` tags is something a contributor can read top to bottom and
recognize as "the class, with some blanks." An AST-builder version of the
same generator would read as tree-construction code with no visual
resemblance to the class it produces.

How it fits this project
=========================

Two modules do all the rendering. ``adaptation/generator_factory.py`` holds one
template, ``_GENERATOR``, from which every table's generator is made.
``core/template_generator.py`` holds three: the runner script ``generate.py``,
the output directory's ``README.md``, and the starting points for writing a
generator by hand, which are one template with three levels.

``tdw deploy`` ties this to a real database and writes the rendered files to
disk.

Inline ``Template``, not a configured environment
===================================================

Neither module builds a Jinja2 ``Environment`` with a ``FileSystemLoader``
pointed at template files on disk. Both create ``jinja2.Template`` objects from
triple-quoted strings at module level:

.. code-block:: python

   from jinja2 import Template

   _GENERATOR = Template('''\
   ...
   class {{ class_name }}Generator:
       """Generates rows for the table named in TABLE.
   ...
   ''')

There are no ``.j2`` files anywhere in the repository. The template sits next to
the Python that feeds it and is parsed once, when the module is imported. The
cost is losing syntax highlighting on the embedded text.

The template decides the shape, Python decides the values
==========================================================

The template contains no knowledge of types or column names. By the time it is
rendered, Python has settled the expression for every column, and the template
only places them:

.. code-block:: jinja

       row = {
   {%- for column in columns %}
           {{ column.name }}: {{ column.expression }},
   {%- endfor %}
       }

``column.expression`` is source text such as ``self.fake.email()``, chosen by
``value_expression`` in ``core/values.py`` (see :doc:`faker`). Keeping those
decisions out of the template means they can be tested one at a time, without
rendering anything.

What the template does decide is which parts of the class exist. A table without
unique columns or shared key columns gets a short ``_next_row``. Otherwise it
gets the loop that tries again, on a collision or when no parent rows fit
together:

.. code-block:: jinja

       def _next_row(self) -> Dict[str, Any]:
   {%- if unique or uses_matching %}
           for _ in range(1000):
               row = self._row(self._count + 1)
               ...
   {%- else %}
           row = self._row(self._count + 1)
   {%- endif %}

In the same way, the helpers ``_parent``, ``_date`` and ``_datetime`` and the
imports they need appear only in modules that use them. A person who opens the
file finds nothing in it that the table does not need.

Whitespace control shapes the emitted Python
==============================================

In HTML, the whitespace ``{% if %}``/``{% endif %}`` tags leave behind is
cosmetic: a browser collapses it. In generated Python, indentation is the
block structure itself, so the same whitespace is load-bearing. The leading
``{%-`` in the examples above removes the line break and indentation before the
tag, so the tag's own line leaves nothing behind in the output, whether or not
its block is rendered.

Getting this wrong does not just look untidy. A misplaced marker joins two
statements on one line or puts one at the wrong depth, and the module no longer
compiles.

No autoescaping, and rightly so
================================

Nothing in this codebase turns on ``autoescape``, and Jinja2 leaves it off by
default. That is correct here. Autoescaping replaces characters such as ``'`` and
``<`` with HTML entities, to stop a value from being interpreted as markup in a
browser. In a Python file, ``&#39;`` is not an apostrophe but five literal
characters. HTML escaping does not make code generation safer; it corrupts it,
because the two formats have entirely different ideas of what needs protecting
from what.

Something else has to do the job, then, and that is the next section.

Database names are untrusted input
===================================

The templates are written by this project, but the data flowing into them comes
from an external database. A table or column name can contain quotes, line breaks
or whatever else its creator put there. Pasted between quotes in a template,
such a name could end the string and continue as code, which would run as soon as
the generator does.

So no database name is pasted. A name reaches generated code in one of two ways:

- **As a string literal made by** ``repr()``. The template receives the finished
  literal, quotes and escapes included, which is why it says
  ``{{ column.name }}`` and not ``'{{ column.name }}'``.
- **As an identifier made by** ``core/identifiers.py``, for file, module and
  class names. ``module_name`` keeps only ASCII letters, digits and underscores,
  and avoids Python keywords, the names that Windows reserves, and the names of
  modules that generated code imports or that come with Python, so that a table
  called ``calendar`` does not stand in for the module.
  ``order-details`` becomes ``order_details.py`` and ``OrderDetailsGenerator``.
  If two names come out the same, the later one gets a number.

.. code-block:: python

   columns=[{"name": repr(c.name), "expression": expressions[c.name]} for c in columns],

Expressions are built from fixed text, numbers and ``repr()`` only. The table's
name also does not appear in comments or docstrings; the class describes itself
as generating rows "for the table named in TABLE", and ``TABLE`` is a string
literal like the others. ``tests/test_hostile_input.py`` deploys a database full
of hostile names and checks that nothing in them runs.

Sharp edges and limits
=======================

**Jinja2 does not know that it is writing Python.** ``.render()`` will hand back
a broken module without complaint. ``create_generators_from_schema`` therefore
compiles every result, and replaces one that does not compile with a simplified
generator, with a warning. After that the constraint check runs every generator
once. Neither proves that the values are right, but a module that cannot run does
not go unnoticed.

**A template is harder to read than its output.** ``_GENERATOR`` combines
several conditions, and nobody can see at a glance what a given table will get.
Read a generated file first, then the template.

**The starting points are deliberately plain.** The templates in
``generators/templates/`` do not check for uniqueness. The intermediate and
advanced ones have a helper for foreign keys, ``_reference``, and leave it to you
to use it.

Learn more resources
=====================

**Official documentation**

- `Template Designer Documentation <https://jinja.palletsprojects.com/en/stable/templates/>`_: the full reference for whitespace control, variable and attribute access, and the conditional and loop syntax these templates use throughout.
- `API <https://jinja.palletsprojects.com/en/stable/api/>`_: documents the ``Template`` and ``Environment`` classes, including the autoescape default this project relies on simply by never overriding it.
- `Sandbox <https://jinja.palletsprojects.com/en/stable/sandbox/>`_: describes ``SandboxedEnvironment``, the mechanism this project would need if it ever rendered a template written by someone other than the project itself.

**Tutorials and blogs**

- `C++ Code Generation with Python and Jinja2 <https://markvtechblog.wordpress.com/2024/04/28/code-generation-in-python-with-jinja2/>`_: a worked example of Jinja2 used to generate source code rather than HTML, the same non-web use this project makes of it.

**Videos**

- `Jinja2 Templating Engine Tutorial <https://www.youtube.com/watch?v=bxhXQG1qJPM>`_ (Mr. Rigden): covers loading templates, variable substitution, control structures, and template inheritance, the general mechanics this project's inline templates build on.
