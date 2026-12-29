"""Choose the Python expression that produces a value for a column.

The declared type decides what is valid; the column name only decides what is
plausible within that. Every expression returned here is source code built from
fixed text, numbers and ``repr()``. Database names never appear in it.

Expressions may use ``self.fake`` (a Faker), ``self.rng`` (a random.Random) and
the helpers ``self._datetime()`` and ``self._date()``.
"""

import re
from typing import Optional

from .models import Column, ConstraintType
from .naming import name_expression, words

_KINDS_BY_NAME = [
    # First match wins, so longer names come before the names they contain.
    (r"\[\]$|^array", "array"),
    (r"^(big|small|tiny|medium)?int(eger)?\d*\b|^(big|small)?serial\b|^year\b", "integer"),
    (r"^bool", "boolean"),
    (r"^(timestamp|datetime)", "datetime"),
    (r"^date\b", "date"),
    (r"^time", "time"),
    (r"^interval", "interval"),
    (r"^(numeric|decimal)", "numeric"),
    (r"^(real|float|double)", "float"),
    (r"^(uuid|uniqueidentifier)", "uuid"),
    (r"^jsonb?$", "json"),
    (r"^(bytea|blob|binary|varbinary|longblob)", "binary"),
    (r"^(inet)\b", "inet"),
    (r"^(cidr)\b", "cidr"),
    (r"^(macaddr)\b", "macaddr"),
    (r"^(money)\b", "money"),
    (r"^(bit)", "bit"),
    (r"^(int4range|int8range|numrange)\b", "number_range"),
    (r"^(daterange)\b", "date_range"),
    (r"^(tsrange|tstzrange)\b", "datetime_range"),
    (r"^(tsvector)\b", "tsvector"),
    (r"^(xml)\b", "xml"),
    (r"^(point)\b", "point"),
    (r"^(oid)\b", "integer"),
    (r"char|^text|text$|^string|^clob|^citext", "string"),
]

_SMALL_INTEGER = re.compile(r"^(smallint|tinyint|int2|smallserial)", re.IGNORECASE)


def kind_of(column: Column) -> str:
    """The family of a column's type, from reflection or else from its declared name."""
    if column.kind:
        return column.kind
    declared = column.data_type.strip().lower()
    for pattern, kind in _KINDS_BY_NAME:
        if re.search(pattern, declared):
            return kind
    return "unknown"


def length_of(column: Column) -> Optional[int]:
    """Maximum text length, from reflection or else from a declaration like VARCHAR(50)."""
    if column.max_length is not None:
        return column.max_length
    match = re.search(r"(?:char|string|bit)[a-z ]*\((\d+)\)", column.data_type.lower())
    return int(match.group(1)) if match else None


def value_expression(column: Column, table_name: str = "") -> str:
    """Source code for a value that is valid for the column's type."""
    if column.enum_values:
        return f"self.rng.choice({tuple(column.enum_values)!r})"
    kind = kind_of(column)
    builder = _BUILDERS.get(kind)
    if builder:
        return builder(column, table_name)
    return "None" if column.nullable else "self.fake.word()"


def is_supported(column: Column) -> bool:
    return bool(column.enum_values) or kind_of(column) in _BUILDERS


def value_count(column: Column) -> Optional[int]:
    """Roughly how many different values the expression can give, if that is a small number."""
    if column.enum_values:
        return len(column.enum_values)
    kind = kind_of(column)
    if kind == "boolean":
        return 2
    if kind == "integer":
        match = re.search(r"randint\((\d+), (\d+)\)", value_expression(column))
        return int(match.group(2)) - int(match.group(1)) + 1
    if kind == "bit":
        return 2 ** min(length_of(column) or 1, 30)
    if kind == "date":
        return 1500
    if kind == "string":
        expression = value_expression(column)
        choices = re.search(r"choice\(\((.*)\)\)", expression)
        if choices:
            return choices.group(1).count(",") + 1
        for call, count in (("country_code", 190), ("currency_code", 150), ("language_code", 60),
                            ("state_abbr", 50), ("first_name", 650), ("last_name", 950), ("job()", 600),
                            ("self._date(", 1800), ("country()", 190), ("state()", 50), ("color_name", 130)):
            if call in expression:
                return count
        limit = length_of(column)
        if limit is not None and limit < 5:
            return 26 ** limit
    if kind == "numeric" and column.precision is not None and column.precision <= 5:
        return 10 ** column.precision
    return None if is_supported(column) else 500


# -- numbers -----------------------------------------------------------------

def _integer(column: Column, table_name: str) -> str:
    named = words(column.name)
    if "year" in named:
        return "self.rng.randint(1990, 2025)"
    if named & {"rating", "stars"}:
        return "self.rng.randint(1, 5)"
    if named & {"age"}:
        return "self.rng.randint(18, 90)"
    if named & {"quantity", "qty"}:
        return "self.rng.randint(1, 10)"
    if named & {"percent", "percentage", "pct"}:
        return "self.rng.randint(0, 100)"
    if _is_unique(column):
        return f"self.rng.randint(1, {integer_limit(column)})"
    return f"self.rng.randint(1, {min(1000, integer_limit(column))})"


def _is_unique(column: Column) -> bool:
    return ConstraintType.UNIQUE in column.constraints or column.is_primary_key


def integer_limit(column: Column) -> int:
    """The largest value that is safe for the column's integer type."""
    declared = column.data_type.lower()
    if declared.startswith("tiny"):
        return 100
    if declared.startswith(("smallint", "smallserial", "int2")):
        return 32_000
    return 1_000_000_000


def _numeric(column: Column, table_name: str) -> str:
    precision, scale = _precision(column)
    if scale is None:
        scale = 2
    whole_digits = max(precision - scale, 0) if precision else 6
    limit = 10 ** whole_digits - 1
    named = words(column.name)
    if named & {"rating", "stars"} and limit >= 5:
        low, high = 1, 5
    elif named & {"rate", "ratio", "discount", "tax"}:
        low, high = 0, min(limit, 1)
    elif named & {"latitude", "lat"} and limit >= 90:
        low, high = -90, 90
    elif named & {"longitude", "lon", "lng"} and limit >= 180:
        low, high = -180, 180
    else:
        low, high = 0, min(limit, 1000)
    if scale <= 0:
        return f"self.rng.randint({low}, {max(high, 0)})"
    if high == 0:
        # NUMERIC(2, 2) and the like hold only fractions.
        return f"self.rng.randrange({10 ** min(precision or scale, scale)}) / {10 ** scale}"
    return f"round(self.rng.uniform({low}, {high}), {min(scale, 6)})"


def _precision(column: Column):
    if column.precision is not None or column.scale is not None:
        return column.precision, column.scale
    match = re.search(r"\((\d+)\s*(?:,\s*(\d+))?\)", column.data_type)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2) or 0)


def _float(column: Column, table_name: str) -> str:
    plain = Column(column.name, "numeric")
    return _numeric(plain, table_name)


def _money(column: Column, table_name: str) -> str:
    return "f'{self.rng.uniform(1, 1000):.2f}'"


# -- dates and times ---------------------------------------------------------

def _is_birth(column: Column) -> bool:
    return bool(words(column.name) & {"birth", "birthday", "birthdate", "dob", "born"})


def _date(column: Column, table_name: str) -> str:
    return "self._date(1950, 2005)" if _is_birth(column) else "self._date()"


def _datetime(column: Column, table_name: str) -> str:
    return "self._datetime(1950, 2005)" if _is_birth(column) else "self._datetime()"


def temporal_kind(column_name: str) -> Optional[str]:
    """'date' or 'datetime' when a name says so, for databases that store dates as text."""
    name = column_name.lower()
    if "timestamp" in name or "datetime" in name:
        return "datetime"
    parts = [part for part in re.split(r"[^a-z0-9]+", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", column_name).lower()) if part]
    if not parts:
        return None
    if parts[-1] == "at" and len(parts) > 1:
        return "datetime"
    if parts[-1] in ("date", "birthday", "birthdate", "dob"):
        return "date"
    return None


# -- text --------------------------------------------------------------------

def _string(column: Column, table_name: str) -> str:
    limit = length_of(column)
    expression, longest = _text(column, table_name, limit)
    if "self.rng.choice(" in expression and _is_unique(column):
        # A handful of values would run out.
        longest = min(limit or 50, 50)
        expression = f"self.fake.text(max_nb_chars={longest})" if longest >= 5 else f"self.fake.lexify('{'?' * longest}')"
    if limit is not None and (longest is None or longest > limit):
        return f"{_group(expression)}[:{limit}].strip()"
    return expression


def _group(expression: str) -> str:
    """Parenthesize unless a slice can follow the expression directly."""
    return expression if re.fullmatch(r"self\.fake\.\w+\([^()]*\)", expression) else f"({expression})"


def _text(column: Column, table_name: str, limit: Optional[int]):
    """An expression and the longest text it can produce, or None if unbounded."""
    named = words(column.name)
    if limit is not None and limit <= 0:
        return "''", 0

    temporal = temporal_kind(column.name)
    if temporal == "datetime" and (limit is None or limit >= 19):
        return f"{_datetime(column, table_name)}.isoformat(sep=' ')", 19
    if temporal == "date" and (limit is None or limit >= 10):
        return f"{_date(column, table_name)}.isoformat()", 10

    codes = _codes(named, limit)
    if codes:
        return codes

    if (named & {"id", "uuid", "guid"}) or "uuid" in column.name.lower():
        if limit is None or limit >= 36:
            return "self.fake.uuid4()", 36
        return f"self.fake.hexify('{'^' * limit}')", limit

    if limit is not None and limit < 5:
        return f"self.fake.lexify('{'?' * limit}')", limit

    if "email" in named or "mail" in named:
        if limit is not None and limit < 40:
            # .test is reserved, so these can never be anyone's address.
            letters = min(limit - 7, 12)
            if letters >= 1:
                return f"self.fake.lexify('{'?' * letters}@a.test').lower()", letters + 7
            return f"self.fake.lexify('{'?' * limit}')", limit
        return "self.fake.email()", None
    if named & {"phone", "mobile", "telephone", "fax", "cell"}:
        return "self.fake.numerify('###-###-####')", 12
    if named & {"url", "website", "link", "homepage", "uri"}:
        return "self.fake.url()", None
    if named & {"name", "surname", "forename", "firstname", "lastname", "username", "fname", "lname",
                "fullname", "nickname", "login", "filename", "hostname"} or column.name.lower().endswith("name"):
        return name_expression(column.name, table_name), None
    if named & {"ip"}:
        return "self.fake.ipv4()", 15
    if named & {"street", "address"}:
        return "self.fake.street_address()", None
    if "city" in named or "town" in named:
        return "self.fake.city()", None
    if "country" in named:
        return "self.fake.country()", None
    if named & {"state", "province", "region"}:
        return "self.fake.state()", None
    if named & {"zip", "zipcode", "postcode", "postal"}:
        return "self.fake.postcode()", 5
    if named & {"company", "organization", "organisation", "employer", "vendor", "supplier"}:
        return "self.fake.company()", None
    if named & {"color", "colour"}:
        return "self.fake.color_name()", None
    if named & {"job", "occupation", "profession"}:
        return "self.fake.job()", None
    if "status" in named:
        return "self.rng.choice(('pending', 'active', 'completed', 'cancelled'))", 9
    if "gender" in named or "sex" in named:
        return "self.rng.choice(('female', 'male', 'other'))", 6
    if named & {"sku", "code", "ref", "reference", "number", "serial", "barcode"}:
        return "self.fake.bothify('??-######').upper()", 9
    if "title" in named:
        return "self.fake.sentence(nb_words=4).rstrip('.')", None
    if named & {"description", "comment", "body", "content", "notes", "note", "bio", "summary", "message"}:
        size = min(limit or 200, 200)
        return f"self.fake.text(max_nb_chars={size})", size
    if "category" in named:
        return "self.rng.choice(('Books', 'Clothing', 'Electronics', 'Home', 'Sports'))", 11
    size = min(limit or 50, 50)
    return f"self.fake.text(max_nb_chars={size})", size


def _codes(named: set, limit: Optional[int]):
    """Standard codes for short columns, such as country CHAR(2)."""
    if "country" in named and limit == 2:
        return "self.fake.country_code()", 2
    if "country" in named and limit == 3:
        return "self.fake.country_code(representation='alpha-3')", 3
    if "currency" in named and (limit is None or limit >= 3):
        return "self.fake.currency_code()", 3
    if named & {"language", "locale", "lang"} and limit is not None and 2 <= limit < 5:
        return "self.fake.language_code()", None
    if named & {"state", "province"} and limit == 2:
        return "self.fake.state_abbr()", 2
    return None


# -- everything else ---------------------------------------------------------

def _array(column: Column, table_name: str) -> str:
    item = column.item if column.item is not None else Column("item", column.data_type.rstrip("[]") or "text")
    item.nullable = False
    expression = "self.fake.word()" if kind_of(item) == "string" and length_of(item) is None and not item.enum_values \
        else value_expression(item)
    return f"[{expression} for _ in range(self.rng.randint(1, 3))]"


def _binary(column: Column, table_name: str) -> str:
    return f"self.rng.getrandbits({8 * _bytes(column)}).to_bytes({_bytes(column)}, 'big')"


def _bytes(column: Column) -> int:
    return max(1, min(column.max_length or 16, 16))


def _bit(column: Column, table_name: str) -> str:
    return f"''.join(self.rng.choice('01') for _ in range({length_of(column) or 1}))"


def _fixed(source: str):
    return lambda column, table_name: source


_BUILDERS = {
    "string": _string,
    "integer": _integer,
    "numeric": _numeric,
    "float": _float,
    "money": _money,
    "boolean": _fixed("self.rng.random() < 0.5"),
    "date": _date,
    "datetime": _datetime,
    "time": _fixed("self._datetime().time().isoformat()"),
    "interval": _fixed("f'{self.rng.randint(1, 72)} hours'"),
    "uuid": _fixed("self.fake.uuid4()"),
    "json": _fixed("json.dumps({'label': self.fake.word(), 'value': self.rng.randint(1, 100)})"),
    "binary": _binary,
    "array": _array,
    "inet": _fixed("self.fake.ipv4()"),
    "cidr": _fixed("self.fake.ipv4(network=True)"),
    "macaddr": _fixed("self.fake.mac_address()"),
    "bit": _bit,
    "number_range": _fixed("f'[{self.rng.randint(1, 50)},{self.rng.randint(51, 100)})'"),
    "date_range": _fixed("f'[{self._date(2020, 2021)},{self._date(2023, 2024)})'"),
    "datetime_range": _fixed("f'[{self._datetime(2020, 2021)},{self._datetime(2023, 2024)})'"),
    "tsvector": _fixed("self.fake.word()"),
    "xml": _fixed("f'<value>{self.fake.word()}</value>'"),
    "point": _fixed("f'({self.rng.randint(0, 100)},{self.rng.randint(0, 100)})'"),
}
