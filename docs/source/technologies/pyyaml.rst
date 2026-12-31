======
PyYAML
======

``tdw deploy`` writes two kinds of YAML file for a person to open and read: the
scenarios, which hold the number of rows per table and are meant to be edited,
and ``config.yaml``, a summary of the analyzed structure. A person can read them
in any editor and add a comment explaining why a count was set. PyYAML is the
library ``pyproject.toml`` pins (``pyyaml>=6.0.1``) to write these files and to
read an edited scenario back in.

For output meant for programs, ``tdw analyze --format json`` uses the standard
library's ``json`` module.

The idea underneath
--------------------

YAML was designed as a human friendly superset of JSON. PEP 518, the Python
packaging proposal that chose a file format for ``pyproject.toml``, puts it
this way: "The YAML format was designed to be a superset of JSON while being
easier to work with by hand." Every JSON document is valid YAML; YAML adds
comments, unquoted scalars, block indentation instead of braces, and several
ways to write the same value.

That extra flexibility is also where the ambiguity comes from. A YAML
scalar with no quotes around it is not automatically a string: the parser
has to guess a type from its shape, and the guessing rules produce
surprises that do not arise in JSON. The best known case is called the
Norway problem: a bare ``NO``, written as a country code, resolves
to the boolean ``False`` rather than the two letter string, because YAML's
implicit typing rules treat ``no`` (in several cases) as a boolean literal.
Numbers carry the same kind of surprise. PyYAML's own resolver, the
component that decides which type an unquoted scalar gets, registers
``yes|Yes|YES|no|No|NO|true|True|TRUE|false|False|FALSE|on|On|ON|off|Off|OFF``
as an implicit boolean, a leading zero followed by octal digits
(``0[0-7_]+``) as an implicit octal integer, and a run of digits broken up
by colons (``[1-9][0-9_]*(?::[0-5]?[0-9])+``) as an implicit sexagesimal
(base 60) integer. None of that is a PyYAML bug; it is what the YAML 1.1
Core Schema, the rule set PyYAML's own project description says it
implements ("a complete YAML 1.1 parser"), specifies. YAML 1.2, published in
2009, tightened these rules specifically to remove the ``NO``-becomes-false
surprise and to make YAML strictly JSON compatible, but a project pinning
PyYAML, as this one does, is bound by what PyYAML itself resolves, not by
what the newer specification recommends.

The second problem is safety. A format stays "just data" only if whatever reads
it refuses to build anything except data. JSON's grammar has no way to say "construct this
class" or "call this function"; a JSON decoder can only ever hand back
dicts, lists, strings, numbers, booleans, and null, which is why the
standard library's ``json`` module has one loading function, not a safe one
and an unsafe one. YAML's grammar is not limited that way. PyYAML's own
documentation states the consequence directly: "It is not safe to call
yaml.load with any data received from an untrusted source! yaml.load is as
powerful as pickle.load and so may call any Python function." The restricted
counterpart is ``safe_load``, whose docstring reads, "Resolve only basic YAML tags. This is known
to be safe for untrusted input." A deserializer that can construct arbitrary
objects turns a configuration file into something closer to a program than
to data; ``safe_load`` is what puts that boundary back.

PEP 518 names both of these problems, size and safety, as the reasons
``pyproject.toml`` uses TOML rather than YAML. On size: "the specification is
large: 86 pages if printed on letter-sized paper," which leaves room for one
parser to accept a document another rejects. On safety, in the PEP's own
words: "YAML itself is not safe by default." And: "The specification allows
for the arbitrary execution of code which is best avoided when dealing with
configuration data." The PEP goes on to note that PyYAML does offer a safe
loading function as a way around that default, and safe loading is what this
project uses everywhere it reads YAML back.
TOML favors being small and unambiguous, which suits build metadata that a tool
reads automatically. YAML favors being comfortable for a person to write and
comment, which suits the scenario files this project gives its users.

How it fits this project
-------------------------

Three modules of the tool import ``yaml``. ``adaptation/config_builder.py``
writes the scenarios and ``config.yaml``. ``cli/analyze.py`` writes a short
summary for ``tdw analyze --output``. ``core/validators.py`` reads files that
``tdw validate`` or the API is asked to check. A fourth reader is not part of the
tool but written by it: the generated ``generate.py`` loads the scenario you
name. PyYAML in this codebase carries data only between the code and a person
reading or writing a file, never between two parts of the running program.

Writing files a person will edit
---------------------------------------------

All YAML that ``tdw deploy`` writes goes through one function in
``config_builder.py``:

.. code-block:: python

   def _dump(data: Dict[str, Any]) -> str:
       return yaml.safe_dump(data, default_flow_style=False, sort_keys=False, allow_unicode=True)

``default_flow_style=False`` gives block style, one key per line, rather than the
inline ``{a: 1, b: 2}`` style YAML also allows. ``sort_keys=False`` keeps the
order in which the dictionary was built, so that a scenario starts with its name.
``allow_unicode=True`` keeps a table name such as ``日本語`` readable. And
``safe_dump`` refuses anything that is not plain data, where ``dump`` would write
a Python-specific tag that a safe loader cannot read back.

A scenario comes out like this:

.. code-block:: yaml

   name: testing
   description: Minimal data for tests and development
   entities:
     categories: 5
     order_items: 30
     orders: 30
     products: 25
     users: 10

``config.yaml`` is a summary for people. Nothing reads it, so editing it changes
nothing.

Reading a scenario back
---------------------------------------------------------

``generate.py`` reads the scenario with ``yaml.safe_load`` and takes its
``entities``. A table that is not listed is not generated. A name that does not
match a table, or a count that is not a whole number of at least 0, stops the
script with a message.

The validator is stricter about what it loads, because it may be given files from
others. ``safe_load`` prevents code from running, but it still accepts *aliases*,
with which a few lines can refer to each other and expand into gigabytes. The
validator uses a loader that refuses them:

.. code-block:: python

   class _PlainLoader(yaml.SafeLoader):
       """Safe loading without aliases, which let a few lines expand into gigabytes."""

       def compose_node(self, parent, index):
           if self.check_event(yaml.events.AliasEvent):
               raise yaml.YAMLError("aliases (*name) are not supported in scenarios")
           return super().compose_node(parent, index)

It then requires an ``entities`` section in which every value is a whole number,
zero or more. It warns about a missing ``name`` and about counts above 100,000.
It does not know your schema, so a misspelled table name passes.

Output formats of tdw analyze
------------------------------------------------------------------

``tdw analyze --format json`` uses the standard library's ``json`` module. With
the other formats, ``--output`` saves a short summary as YAML. JSON is for a
program and YAML is for a person.

Sharp edges and limits
-----------------------

There is no unsafe loading. The only call to plain ``yaml.load`` in the project
is the one that passes ``_PlainLoader``, a subclass of ``SafeLoader``.

Type guessing remains. Safe loading restricts which objects can be built, not
how an unquoted scalar is read. The rules quoted in `The idea underneath`_ apply
in full. An entity count written ``010``, meant as "ten, kept aligned", is read as
8. A table called ``on`` or ``no`` has to be quoted as a key, or it becomes a
boolean. The files that ``deploy`` writes are protected from this: PyYAML adds
quotes when it writes a string that would otherwise be read as something else.
The exposure is in what a person types.

Comments are not kept. PyYAML drops comments when it loads a file. That does
no harm here, since nothing in the project rewrites a file it has read. But
``tdw deploy --force`` writes the scenarios anew, and your edits and comments
are lost.

Further reading
---------------

**Official documentation**

- `PyYAML Documentation <https://pyyaml.org/wiki/PyYAMLDocumentation>`_: the
  ``load``/``safe_load``/``dump``/``safe_dump`` API reference, including the
  project's own warning against calling ``yaml.load`` on untrusted input,
  quoted above.
- `PyYAML yaml.load(input) Deprecation <https://github.com/yaml/pyyaml/wiki/PyYAML-yaml.load(input)-Deprecation>`_:
  the project's own account of why the ``Loader`` argument to ``yaml.load``
  stopped being optional, and what changed for callers across releases.
- `PyYAML on PyPI <https://pypi.org/project/PyYAML/>`_: the package's own
  description, including the line stating it implements "a complete YAML 1.1
  parser," the fact this page's Norway problem discussion depends on, for
  the ``pyyaml>=6.0.1`` range this project pins.
- `YAML Ain't Markup Language (YAML) Version 1.2.2 <https://yaml.org/spec/1.2.2/>`_:
  the current specification, including the Core Schema and the tightened
  implicit typing rules that PyYAML's older, 1.1 based resolver does not
  implement.
- `PEP 518, Specifying Minimum Build System Requirements for Python Projects <https://peps.python.org/pep-0518/>`_:
  the Python packaging community's own record of why ``pyproject.toml`` uses
  TOML instead of YAML, quoted at length in "The idea underneath."

**Tutorials and blogs**

- `Fully loaded: testing vulnerable PyYAML versions <https://semgrep.dev/blog/2022/testing-vulnerable-pyyaml-versions/>`_
  (Semgrep): which PyYAML releases and loaders are exploitable, background for
  checking which loader a project uses.
- `YAML: The Norway Problem <https://www.bram.us/2022/01/11/yaml-the-norway-problem/>`_
  (Bram.us): a write-up of the unquoted-``NO``-becomes-``false`` failure.

**Videos**

- `What about the YAML "Norway" Problem? <https://www.youtube.com/watch?v=mIcdYkKu1CE>`_
  (RWXROB): a short, live demonstration of the same implicit-boolean surprise
  against a YAML parser.
