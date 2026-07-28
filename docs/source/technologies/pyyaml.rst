======
PyYAML
======

Test Data Workbench generates several files a team member is expected to
open, read, and hand edit: a project's ``config.yaml``, its per-scenario
entity counts, a contribution guide describing what a beginner versus an
advanced contributor is safe to touch, and an environment variable template.
None of that is meant to be consumed only by another program; it is meant to
sit on a screen, take a stray comment explaining why a count was set the way
it was, and survive being opened in whatever editor a contributor already
has open. PyYAML is the library ``pyproject.toml`` pins (``pyyaml>=6.0.1``)
to produce that legible text, and, in exactly two places, to read a
contributor's edited version of it back in.

The same project also has a machine facing serialization path: ``tdw
analyze --format json`` goes through the standard library's ``json`` module,
not PyYAML, at all. Which module a given command reaches for tracks one
question: is the file meant to be typed and read by a person, or only ever
produced and consumed by a program. The "One command, two serializers"
section below shows the same CLI command choosing between the two.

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
surprises a JSON reader never has to think about. The best known case has a
name, the Norway problem: a bare ``NO``, written as a country code, resolves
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

There is a second, sharper kind of ambiguity underneath the readability
tradeoff, and it is the one this page's Sharp edges section is built around.
A format stays "just data" only if whatever reads it refuses to build
anything except data. JSON's grammar has no way to say "construct this
class" or "call this function"; a JSON decoder can only ever hand back
dicts, lists, strings, numbers, booleans, and null, which is why the
standard library's ``json`` module has one loading function, not a safe one
and an unsafe one. YAML's grammar is not limited that way. PyYAML's own
documentation states the consequence directly: "It is not safe to call
yaml.load with any data received from an untrusted source! yaml.load is as
powerful as pickle.load and so may call any Python function." The library's
restricted counterpart is explicit about the tradeoff it makes instead: the
``safe_load`` docstring reads, "Resolve only basic YAML tags. This is known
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
loading function as a way around that default, which is exactly the function
this project uses everywhere it reads YAML back, as the next section shows.
TOML's design favors being small and unambiguous, a good fit for build
metadata a tool reads automatically with no person in the loop; YAML's
design favors being comfortable for a person to write and comment, a good
fit for the scenario and team files this project hands to contributors. This
project uses each format where its own tradeoff actually pays off.

How it fits this project
-------------------------

``pyyaml`` is imported in exactly five files, and the traffic runs in one
direction almost everywhere. ``src/test_data_workbench/adaptation/config_builder.py``
(three calls), ``src/test_data_workbench/cli/analyze.py`` (one call, inside
``save_analysis_results``), and ``src/test_data_workbench/cli/team.py`` (one
call, inside ``create_team_config``) only ever call ``yaml.dump``: they turn
this project's own in memory data into YAML text for a human to read, and
never parse that text back themselves. ``src/test_data_workbench/cli/validate.py``
(inside ``ContributionValidator._validate_yaml_contribution``) and
``src/test_data_workbench/core/validators.py`` (inside
``TeamContributionValidator._validate_yaml_contribution``) are the only two
places this project ever parses a YAML file it did not just generate itself,
and both call ``yaml.safe_load``. PyYAML in this codebase is entirely a
human boundary tool: it never carries data between two parts of the running
program, only between this project's code and a person reading or writing a
file by hand.

Generating configuration a person will edit
---------------------------------------------

``ConfigurationBuilder.create_team_config_file`` builds the main
``config.yaml`` a generated project ships with. The dictionary it builds is
ordered deliberately, version first, then project metadata, then scenarios,
generators, and a ``team`` block of safety flags, and the dump call is
written to preserve that order rather than alphabetize it:

.. code-block:: python

   config = {
       'version': '4.0',
       'project': {...},
       'scenarios': {},
       'generators': {},
       'team': {
           'safe_mode': True,
           'fallback_enabled': True,
           'validation_required': True
       }
   }
   ...
   return yaml.dump(config, default_flow_style=False, sort_keys=False)

``default_flow_style=False`` is what makes the output block style, one key
per line with indentation, rather than the inline ``{a: 1, b: 2}`` flow
style YAML also allows; block style is what a person actually wants to
scroll and edit. ``sort_keys=False`` keeps the dict's own insertion order
in the emitted file instead of PyYAML's default of alphabetizing keys.
``create_contribution_guide`` (the same class, building
``contribution_guide.yaml``) makes the identical two choices. ``create_env_template``,
the third ``yaml.dump`` call in this file, does not:

.. code-block:: python

   return yaml.dump(template, default_flow_style=False)

With no ``sort_keys`` argument, PyYAML's default (``sort_keys=True``)
applies, so the ``environment`` block's ``database``, ``generation``, and
``team`` keys come out alphabetized rather than in the order the dict
literal defines them, a small inconsistency with the other two methods in
the same file. The values that template writes are shell style placeholders,
for example ``'${DB_HOST:localhost}'``: to PyYAML that is nothing but a
string. Nothing in this project, and nothing in PyYAML itself, expands
``${VAR:default}`` syntax; whatever process eventually reads the rendered
``.env.template`` file is responsible for that substitution on its own.

``cli/team.py``'s ``create_team_config`` follows the same block style,
ordered dump pattern for ``team_config.yaml``, including a value computed
from the registered team, not just copied from a template:

.. code-block:: python

   config = {
       "team": team_info,
       ...
       "safety": {
           "validation_required": True,
           "auto_backup": True,
           "feature_flags": {
               "experimental": False,
               "advanced_features": any(m["skill"] == "advanced" for m in team_info["members"]),
           },
       },
       ...
   }
   ...
   yaml.dump(config, f, default_flow_style=False)

``advanced_features`` is a genuine Python ``bool`` by the time it reaches
``yaml.dump``, so it always renders as the literal ``true``/``false`` PyYAML
uses for booleans, not as a word from the ``yes``/``no``/``on``/``off``
family the Norway problem section above describes; that ambiguity only
becomes a live risk for values a person types by hand later, not for
anything this project's own dump calls emit.

Reading a contribution back: the safe_load call sites
---------------------------------------------------------

The round trip this project actually implements is: ``ConfigurationBuilder``
dumps a scenario or config file for a person to look at; a team member edits
it, most often the entity counts inside a scenario's ``entities`` block; and
``tdw validate`` reads the edited file back with ``yaml.safe_load`` before
treating it as a valid contribution. The two implementations of that read
are close to identical. ``cli/validate.py``:

.. code-block:: python

   import yaml

   with open(file_path, "r", encoding="utf-8") as f:
       try:
           data = yaml.safe_load(f)
       except yaml.YAMLError as e:
           return ValidationResult(
               valid=False,
               errors=[f"YAML parsing error: {e}"],
               ...
           )

``core/validators.py``:

.. code-block:: python

   import yaml

   with open(file_path, 'r', encoding='utf-8') as f:
       data = yaml.safe_load(f)

Both then require ``data`` to be a dict, warn if ``name`` is missing, and
require an ``entities`` key whose value is itself a dict of non negative
integer counts. Past that point the two diverge in ways that matter to a
contributor. ``cli/validate.py`` sums every entity's count and warns above a
combined total: ``if total_records > 1_000_000: ... elif total_records == 0:
...``, so a scenario is flagged only if its grand total is either far too
large or exactly zero. ``core/validators.py`` instead checks each entity
individually: ``elif count > 100000: warnings.append(f"Entity '{entity}' has
very large count ({count})...")``, with no check at all for an empty
``entities`` block. A scenario with ten entities at 50,000 rows each, half a
million records total, passes ``cli/validate.py``'s combined threshold
without comment and trips ``core/validators.py``'s per-entity one five
times over. Whether that split is a deliberate second, stricter gate or
duplicated logic that has quietly drifted is not stated anywhere in the
code; what is certain is that the same file can be judged fine by one
validator's numbers and flagged by the other's, depending on which one is
asked.

Neither implementation checks the parsed structure against a real,
discovered schema. Both accept any dict shaped correctly, regardless of
whether its entity names, ``users``, ``orders``, or a typo of either,
correspond to a table :doc:`sqlalchemy` reflection actually found.
``TeamContributionValidator`` even accepts an optional ``schema_info`` in
its constructor and builds a ``SchemaValidator`` from it when one is given,
but ``_validate_yaml_contribution`` never touches ``self.schema_validator``;
that cross check only runs from ``_validate_python_contribution``, against
already generated data records, never against a submitted YAML file. A
scenario that references a table name nothing in the schema matches passes
``tdw validate`` cleanly and would only fail later, somewhere further from
the point a contributor could have been told what was actually wrong.

One command, two serializers: analyze and its output formats
------------------------------------------------------------------

``tdw analyze`` (``cli/analyze.py``) is where this project's JSON path and
YAML path sit closest together, one file apart. ``display_json_format``
handles ``--format json`` with the standard library, not PyYAML:

.. code-block:: python

   if output_file:
       with open(output_file, "w") as f:
           json.dump(result, f, indent=2)
   else:
       console.print(json.dumps(result, indent=2))

``save_analysis_results`` handles the other case, the default ``table``
format combined with ``--output``, and reaches for ``yaml`` instead:

.. code-block:: python

   import yaml

   result = {
       "analysis_results": {...},
       "entity_mapping": {
           table.name: table.entity_type.value
           for table in schema_info.tables
       },
       "suggested_generators": sorted(set(...)),
   }

   with open(output_file, "w") as f:
       yaml.dump(result, f, default_flow_style=False)

The same command, pointed at the same database, produces JSON when
``--format json`` says the output is for a script or another tool to
consume, and YAML when the default, human oriented ``table`` format is
combined with ``--output`` to keep a copy of what was found. The choice of
serializer tracks the audience for the file, exactly the distinction "The
idea underneath" draws between the two formats.

Sharp edges and limits
-----------------------

Every file in this repository that imports ``yaml`` was read for this page,
and ``src/`` and ``tests/`` were both grepped for ``yaml.load``,
``yaml.Loader``, ``FullLoader``, ``UnsafeLoader``, and ``unsafe_load``. The
result is clean. The only two places this project parses a YAML file it did
not just generate itself, ``cli/validate.py``'s
``ContributionValidator._validate_yaml_contribution`` and
``core/validators.py``'s ``TeamContributionValidator._validate_yaml_contribution``,
both call ``yaml.safe_load``. Nothing in the repository calls bare
``yaml.load``, passes ``Loader=yaml.Loader`` or ``Loader=yaml.FullLoader``,
or calls ``yaml.unsafe_load``. That is exactly the right choice at both call
sites: a "contribution" in this project's own vocabulary is a file a team
member, not this project's own generation code, wrote or edited by hand
before ``tdw validate`` looks at it, which is precisely the untrusted input
case PyYAML's documentation warns about.

The five ``yaml.dump`` call sites all use the plain ``Dumper``, not
``safe_dump``, and every one hands it a dict built from plain ``str``,
``int``, ``bool``, ``list``, and ``dict`` values that this project's own
code constructed, so nothing unsafe is emitted today. But nothing at these
call sites enforces that going forward the way ``safe_dump`` would:
``safe_dump`` raises if it is ever handed a value outside that plain data
set, while plain ``dump`` would represent an unexpected object, a dataclass
instance, say, using a ``!!python/...`` tag without complaint, quietly
producing a file that is no longer safe for anything downstream to
``safe_load`` and expect data back from. That gap is latent, not live: it
only becomes real the day one of these functions is handed something other
than a plain dict, which does not happen anywhere in this codebase as it
stands.

Type coercion is a real risk on the read side specifically, and
``safe_load`` does not remove it. ``safe_load`` restricts which
*constructor* builds the parsed tree; it says nothing about which
*resolver* decides what tag an unquoted scalar gets in the first place, and
PyYAML's ``SafeLoader``, ``FullLoader``, and ``Loader`` all inherit the same
``Resolver``. The Norway problem regex and the octal and sexagesimal integer
patterns quoted in "The idea underneath" apply to ``yaml.safe_load`` exactly
as much as to unsafe loading. This project's own generated files are
protected from it on the way out: PyYAML's dumper checks whether a plain,
unquoted rendering of a value would resolve back to a different type, and
quotes it if so, which is why ``config['version'] = '4.0'`` comes out of
``create_team_config_file`` as ``version: '4.0'`` rather than the bare
``version: 4.0`` that would silently become a float on the next parse. The
exposure sits entirely in the files a person types by hand and
``tdw validate`` reads back: an entity count written ``010``, meant as "ten,
kept aligned," parses as the integer 8, not 10, since a leading zero reads
as octal; and any future scenario field storing something ``yes``/``no``
shaped, a country code, a flag column, would silently become a boolean the
moment it went unquoted, the same failure the Norway problem reference below
documents.

Learn more resources
---------------------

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
  (Semgrep): which PyYAML releases and loaders are actually exploitable in
  practice, useful background for why this page's clean ``safe_load`` audit
  result is worth checking rather than assuming.
- `YAML: The Norway Problem <https://www.bram.us/2022/01/11/yaml-the-norway-problem/>`_
  (Bram.us): the canonical write-up of the unquoted-``NO``-becomes-``false``
  failure, with the real-world incident this page's type-coercion warning
  draws on.

**Videos**

- `What about the YAML "Norway" Problem? <https://www.youtube.com/watch?v=mIcdYkKu1CE>`_
  (RWXROB): a short, live demonstration of the same implicit-boolean
  surprise against a YAML parser, the concrete version of the resolver
  behavior described above.
