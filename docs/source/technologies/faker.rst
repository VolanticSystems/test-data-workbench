=====================================================================================================
Faker
=====================================================================================================

Faker supplies the values that have to look like something: names, email
addresses, streets, text. Numbers, dates and choices come from Python's own
``random`` module. Faker shows up in this project in two genuinely different
roles, and telling them apart is the point of this chapter.

Why Faker
-----------------------------------------------------------------------------------------------------

A schema-adaptive generator meets tables it has never seen and has to produce
column values for them without a human writing per-field fixtures. Hand-rolled
randomness (``random.randint``, ``random.choice`` over a short list) can fill a
column with something type-valid, but it cannot produce a string that reads as
a name, an email address, or a street. Faker exists to close exactly that gap:
a library of typed data providers whose method names already line up with the
kinds of fields a real schema tends to have (``email``, ``name``, ``address``,
``phone_number``, and so on).

``pyproject.toml`` pins ``faker>=20.1.0`` as a plain runtime dependency, listed
alongside ``sqlalchemy`` and ``code-generation`` in the project's own
``keywords``. That placement is a signal worth noting: Faker is not a
development-only convenience the tool uses internally and then discards. As
the next section explains, most of the project's use of Faker ships in the
code it hands back to you.

The idea underneath
-----------------------------------------------------------------------------------------------------

Faker does not invent anything from entropy. Every ``Faker()`` instance holds
a ``random.Random`` object internally and calls it to pick which template,
which name, which number to return, per Faker's own description of the
``Faker`` class. Python's ``random`` module, in turn, is explicit that it is a
*pseudo-random* number generator: deterministic, not truly random. Its
documentation names the algorithm directly: "Python uses the Mersenne Twister
as the core generator," and warns plainly that this makes it "completely
unsuitable for cryptographic purposes." A dedicated warning box in the same
page tells readers who need real security to reach for the ``secrets`` module
instead.

That distinction matters more for test fixtures than it first looks. Because
the sequence is deterministic given a starting state, seeding the generator
fixes that starting state, and every subsequent call becomes reproducible: two
runs with the same seed and the same version of Faker produce the same
output. That is precisely what a test suite needs. A fixture that changes
between runs turns a reproducible failure into a flaky one; a fixture that
reproduces means a CI failure can be recreated exactly on a developer's own
machine by passing the same seed. "Random" here means "replayable," not
"unpredictable," and that is a feature, not a limitation.

The same determinism is also the reason Faker (and the ``random`` module it
sits on) must never generate anything security-sensitive: a token, a password,
an API key. If the seed or internal state is ever knowable or guessable, every
value the generator has produced or will produce is knowable too. Faker is a
plausibility engine, not an entropy source.

Underneath the ``Faker`` object, data is organized into **providers**: classes
that each own one topical slice of fake data (people, addresses, the internet,
lorem text) and the methods that generate it. Locale-specific data lives
underneath the same provider interface, so a locale-aware provider can back
the same method name, ``address()`` for instance, with a different underlying
data table per locale, without the calling code changing at all. This
project's use of that architecture, or rather its non-use of the locale half of
it, is covered in `Locale: none configured`_ below.

How it fits this project
-----------------------------------------------------------------------------------------------------

Faker plays two distinct roles here, and only one of them is Faker being
called by this project's own code. ``src/test_data_workbench/cli/demo.py``
instantiates a ``Faker()`` and calls it directly to fill the bundled SQLite
demo database. Everywhere else, this project does not call Faker to produce a
value. ``core/values.py`` decides which call a column needs and returns it as
source text, and ``adaptation/generator_factory.py`` and
``core/template_generator.py`` put that text into Python modules through Jinja2
templates (see :doc:`jinja2`). The generator classes that result, and that
``tdw deploy`` writes to disk, contain their own ``from faker import Faker``
and their own calls into it. Faker is a runtime dependency of the code you
receive, as the design decision described in
:doc:`../concepts/design-principles` ("generated code is the product") would
predict.

Two call sites
-----------------------------------------------------------------------------------------------------

Called directly, for the demo
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``build_demo_database`` in ``cli/demo.py`` is the one place where the *tool
itself* runs Faker to produce values, rather than writing code that will. It
creates a single ``Faker()`` instance and passes it to small insert helpers:

.. code-block:: python

   conn.execute(
       "INSERT INTO users (id, username, email, first_name, last_name, created_at) "
       "VALUES (?, ?, ?, ?, ?, ?)",
       (
           i,
           fake.unique.user_name(),
           fake.unique.email(),
           fake.first_name(),
           fake.last_name(),
           _moment(),
       ),
   )

``_moment()`` picks a time in a fixed year. Faker's own relative dates, such as
``date_time_this_year()``, depend on today's date, and would make the same seed
give a different database next year.

Called from the code it writes
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The role that matters is the opposite direction. This is the start of a
generated module, as ``tdw deploy`` writes it for the demo's ``users`` table:

.. code-block:: python

   from faker import Faker

   TABLE = 'users'

   # Columns whose combined values may not repeat.
   UNIQUE = [('username',), ('email',)]


   class UsersGenerator:

       def __init__(self, reference_data: Optional[Dict[str, List[Any]]] = None, seed: Optional[int] = None):
           self.fake = Faker()
           self.rng = random.Random(seed)
           if seed is not None:
               self.fake.seed_instance(seed)

Treat every ``self.fake.something()`` you read in this chapter as a description
of code the tool *writes*, unless the surrounding text says otherwise.

Choosing the call: type first, then name
-----------------------------------------------------------------------------------------------------

``value_expression`` in ``core/values.py`` picks the expression for a column.
**The declared type decides which kinds of value are valid.** Only a text column
can get an email address; an integer column gets an integer, whatever it is
called. Numbers, dates and booleans do not need Faker at all:

.. code-block:: python

   "boolean": _fixed("self.rng.random() < 0.5"),
   "date": _date,
   "datetime": _datetime,
   "time": _fixed("self._datetime().time().isoformat()"),
   "interval": _fixed("f'{self.rng.randint(1, 72)} hours'"),
   "uuid": _fixed("self.fake.uuid4()"),

**The column's name decides what is plausible within the type.** For text, the
name is split into words, so that ``emailAddress`` and ``email_address`` are
read the same way, and the words are looked up in turn:

.. code-block:: python

   if named & {"street", "address"}:
       return "self.fake.street_address()", None
   if "city" in named or "town" in named:
       return "self.fake.city()", None
   if "country" in named:
       return "self.fake.country()", None

The second item is the longest text the expression can produce, or ``None`` if
there is no limit. If that may exceed the length of the column, the expression
is cut to fit: ``self.fake.email()`` becomes ``self.fake.email()[:50].strip()``
for a ``VARCHAR(50)``. Very short columns get values made for the length, such
as ``self.fake.country_code()`` for a ``CHAR(2)`` country.

``name_expression`` in ``core/naming.py`` tells the kinds of name apart: first
and last names, usernames, companies, files, people, and things such as
categories. Names that mean a date, such as ``created_at``, give a date even in
a text column, because SQLite databases usually store dates that way.

If the name says nothing, a text column gets ``self.fake.text()`` of at most 50
characters. :doc:`../concepts/fallback-ladder` describes the whole order.

Primary keys: a counter, not a random number
-----------------------------------------------------------------------------------------------------

An integer primary key is numbered 1, 2, 3 and so on, and so is a
``GENERATED ALWAYS`` identity column. The count continues if ``generate()`` is
called again on the same instance. A real auto-increment
key looks like that, and a counter never repeats. Text and UUID keys get
random values and are checked for uniqueness. A key column that is also a foreign
key takes its value from the parent row. A column that the database computes is
left out of the row.

Seeding: one instance at a time
-----------------------------------------------------------------------------------------------------

A generator has two random sources, a ``random.Random`` and a ``Faker``, and
seeds both. Both belong to the instance. ``Faker.seed()``, by contrast, is a
classmethod that reseeds the source shared by every ``Faker`` in the process,
and ``random.seed()`` does the same for the standard module. With those, creating
a second generator would change what the first one produces next. With
``seed_instance()`` generators cannot disturb each other, or your own code.

``generate.py --seed 42`` does not hand 42 to every generator. Generators that
start from the same state would show the same values in the same positions, so
each table gets its own seed, ``zlib.crc32`` of the given seed and the table
name. If you construct the classes yourself, give them different seeds for the
same reason.

``tdw demo --seed`` does use the process-wide calls, once, before it fills the
demo database. ``tdw deploy`` has no seed option: its files depend only on the
schema.

Uniqueness follows the schema
-----------------------------------------------------------------------------------------------------

Faker does not guarantee unique output by default; two calls to
``fake.email()`` can return the same address, especially as a batch grows.

The analyzer reads the primary key, unique constraints and unique indexes of
each table. If a generator could produce duplicates in them, it remembers the
values it has used and makes a new row on collision. Values are compared without
regard to case, because a database may treat them as equal:

.. code-block:: python

   for _ in range(1000):
       row = self._row(self._count + 1)
       keys = [(columns, tuple(comparable(row[c]) for c in columns)) for columns in UNIQUE]
       keys = [key for key in keys if None not in key[1]]
       if not any(key in self._seen for key in keys):
           self._seen.update(keys)
           break
   else:
       raise LookupError(f"no unused values left for {UNIQUE}")

This works for keys of several columns, which Faker's own ``.unique`` proxy
cannot express. The proxy guards one method at a time, and is used only in the
demo seeder.

Locale: none configured
-----------------------------------------------------------------------------------------------------

Nowhere in this codebase does a ``Faker()`` call pass a locale, so every value
comes from Faker's default locale, ``en_US``. If you need, for instance,
Dutch-shaped addresses, edit the ``Faker()`` call in the generated file to
``Faker("nl_NL")``. The tool has no option for it. Phone numbers are not affected
by the locale, since they are generated from a fixed pattern.

Sharp edges and limits
-----------------------------------------------------------------------------------------------------

**Plausible is not real.** Every value is shaped like real data and is not real
data. Nothing generated by this project, or by Faker generally, should be fed
into anything that validates real-world identity, address, or payment data. The
reverse also holds: ``self.fake.email()`` uses the reserved ``example`` domains,
and the short addresses made for columns under 40 characters end in ``@a.test``,
a domain reserved for testing. A column under 8 characters gets plain letters.

**The same seed needs the same Faker.** Its word lists change between releases.
Pin the version of Faker where you depend on exact values.

**Unique values can run out.** A unique column of a type with few values cannot
fill many rows. The scenarios are capped accordingly, and a unique column whose
name would mean a short list of choices gets free text instead. Asked for more
rows than there are values, the generator gives up after 1,000 attempts at one
row, returns the rows it has, and warns which columns are the problem.

**Never for secrets.** Faker sits on a Mersenne Twister PRNG (see `The idea
underneath`_), the same generator Python's own documentation calls
"completely unsuitable for cryptographic purposes." A ``self.fake.uuid4()`` can
look enough like a token that the temptation exists. It should never be used for
one.

Learn more resources
-----------------------------------------------------------------------------------------------------

Official documentation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- `Welcome to Faker's documentation! <https://faker.readthedocs.io/en/stable/>`_:
  the project's own overview, including how the shared ``random.Random``
  instance and the ``seed()`` method work.
- `Using the Faker Class <https://faker.readthedocs.io/en/stable/fakerclass.html>`_:
  covers ``Faker.seed()`` as a classmethod, ``seed_instance()`` for
  per-instance seeding, which the generated code uses, and the ``.unique``
  proxy.
- `Standard Providers <https://faker.readthedocs.io/en/stable/providers.html>`_:
  the full list of built-in providers, useful when picking a method by hand
  instead of the one this project chose.
- `The Python random module <https://docs.python.org/3/library/random.html>`_:
  Python's own documentation for the module Faker is built on, including the
  Mersenne Twister attribution and the explicit warning that it is not
  suitable for cryptographic or security use.

Tutorials and blogs
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- `Python Faker Library (GeeksforGeeks) <https://www.geeksforgeeks.org/python/python-faker-library/>`_:
  a practical walkthrough of installation, common provider methods, locale
  selection, and seeding, useful as a broader tour than this chapter's
  project-specific focus.

Videos
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- `How to create fake data with Python and Faker | Aiven Developer Tips <https://www.youtube.com/watch?v=WxDA-t7UmPM>`_
  (Aiven): a short, focused walkthrough of installing Faker and generating
  fake records, verified via YouTube's oEmbed API.
