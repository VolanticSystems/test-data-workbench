"""Database schema reverse-engineering for unknown production systems."""

import asyncio
import re
import warnings
from typing import Dict, List, Optional
from pathlib import Path
import pandas as pd
import sqlalchemy as sa
from sqlalchemy import inspect

from test_data_workbench.core.models import (
    SchemaInfo, Table, Column, Relationship, BusinessRule,
    EntityType, ConstraintType, ForeignKey, PIIColumn
)
from test_data_workbench.core.values import kind_of


# Types that SQLAlchemy does not know are handled here, and named in the deploy notes.
warnings.filterwarnings("ignore", "Did not recognize type", sa.exc.SAWarning)

# Column-name substrings that indicate a column likely holds personally
# identifiable information. This is a name-only heuristic - it needs no
# row data, so it works even when metadata_only=True skips every SQL
# statement against table data.
#
# Matching is word-boundary-aware: a keyword must be its own token,
# delimited by string start/end, an underscore, or a camelCase transition
# (handled by _normalize_column_name below). A bare substring like "email"
# appearing mid-word would not match. A tradeoff of this precision-first
# approach: keywords glued together with no separator at all (e.g. a column
# literally named "zipcode" with no underscore) won't match "zip" as a
# bounded token; use snake_case or camelCase column names to be detected.
#
# Deliberate judgment calls (documented, not oversights):
#   - bare "name" is NOT flagged - too ambiguous ("product_name" vs. a
#     person's name); only compound person-name columns are flagged.
#   - "username" is NOT flagged - it's an identifier/handle, not a
#     plaintext contact detail.
#
# "address" is deliberately generic (street/city/zip/postal all imply a
# physical mailing address), but English also uses "address" for other
# concepts ("email address", "IP address"). classify_column_pii() breaks
# such ties by preferring the longest matching keyword, so those get their
# own explicit compound keywords ("email_address", "ip_address") to win
# out over the shorter, more generic "address".
PII_NAME_PATTERNS: Dict[str, List[str]] = {
    "email": ["email", "email_address"],
    "name": ["first_name", "last_name", "full_name"],
    "phone": ["phone"],
    "ssn": ["ssn", "social"],
    "address": ["address", "street", "city", "zip", "postal"],
    "dob": ["dob", "birth"],
    "financial": ["credit", "card", "cvv", "iban"],
    "ip_address": ["ip_address", "ip"],
    "passport": ["passport"],
    "license": ["license"],
}


def _normalize_column_name(name: str) -> str:
    """Lowercase a column name and insert underscores at camelCase
    boundaries, so word-boundary matching works regardless of the
    naming convention the source database uses."""
    with_boundaries = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', name)
    return with_boundaries.lower()


def classify_column_pii(column_name: str) -> Optional[str]:
    """Return the PII category for a column name, or None if it doesn't
    match any known heuristic. Pure name-based check - no DB access.

    When a name matches keywords from more than one category (e.g.
    "ip_address" and "email_address" both contain the bounded token
    "address", which also belongs to the "address" category), the
    longest - i.e. most specific - matching keyword wins, so those are
    categorized as ip_address / email respectively rather than the more
    generic address.
    """
    normalized = _normalize_column_name(column_name)
    best_category: Optional[str] = None
    best_keyword_length = 0
    for category, keywords in PII_NAME_PATTERNS.items():
        for keyword in keywords:
            pattern = r'(?<![a-z0-9])' + re.escape(keyword) + r'(?![a-z0-9])'
            if re.search(pattern, normalized) and len(keyword) > best_keyword_length:
                best_category = category
                best_keyword_length = len(keyword)
    return best_category


def _match_case(tables: List[Table]) -> None:
    """Spell foreign keys the way their target is spelled; SQLite ignores case in names."""
    by_name = {table.name.lower(): table for table in tables}
    for table in tables:
        for key in table.foreign_key_sets:
            target = by_name.get(key.to_table.lower())
            if target:
                key.to_table = target.name
                if not key.to_columns:
                    key.to_columns = [column.name for column in target.primary_keys]
                columns = {column.name.lower(): column.name for column in target.columns}
                key.to_columns = [columns.get(name.lower(), name) for name in key.to_columns]
        broken = [key for key in table.foreign_key_sets if len(key.columns) != len(key.to_columns)]
        for key in broken:
            table.foreign_key_sets.remove(key)
            table.notes.append(f"the reference from {', '.join(key.columns)} to {key.to_table} cannot be followed")


def _column_of_type(name: str, declared) -> Column:
    """A column with the details of a reflected SQLAlchemy type."""
    base = getattr(declared, "data_type", None)
    if type(declared).__name__ == "DOMAIN" and base is not None:
        declared = base
    try:
        data_type = str(declared)
    except Exception:
        data_type = type(declared).__name__
    column = Column(name=name, data_type=data_type)
    if isinstance(declared, sa.Enum):
        column.kind, column.enum_values = "string", list(declared.enums)
        return column
    if isinstance(declared, sa.ARRAY):
        column.kind = "array"
        column.item = _column_of_type("value", declared.item_type)
        return column
    length = getattr(declared, "length", None)
    column.max_length = length if isinstance(length, int) else None
    if isinstance(declared, sa.Numeric) and not isinstance(declared, sa.Float):
        column.precision, column.scale = declared.precision, declared.scale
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


class SchemaDiscoveryError(Exception):
    """The database could not be read, or has nothing to read."""


def discovery_problem(schema: SchemaInfo) -> Optional[str]:
    """Why this schema cannot be used, or None if it can."""
    if "error" in schema.analysis_metadata:
        return f"Could not read the database: {schema.analysis_metadata['error']}"
    if not schema.tables:
        skipped = schema.analysis_metadata.get("skipped_tables")
        if skipped:
            return f"None of the tables could be read: {', '.join(skipped)}"
        others = schema.analysis_metadata.get("other_schemas")
        if others:
            return f"No tables here. Schemas that have tables: {', '.join(others)}. Choose one with --schema."
        return "The database has no tables."
    return None


_BAD_URL = (
    "The connection string is not a valid database URL. The form is "
    "dialect://user:password@host/database, and special characters in the "
    "password must be percent-encoded, for example @ as %40.")


def _describe_error(error: Exception, connection_string: str = "") -> str:
    """One line about an error, without any part of the password."""
    if isinstance(error, sa.exc.ArgumentError) or (
            isinstance(error, ValueError) and "int()" in str(error)):
        return _BAD_URL
    if isinstance(error, ModuleNotFoundError):
        hint = ' Install it with: pip install "test-data-workbench[postgres]"' if error.name in ("psycopg2", "psycopg") else ""
        return f"The database driver '{error.name}' is not installed.{hint}"
    if isinstance(error, sa.exc.NoSuchModuleError):
        return f"Unknown database type '{connection_string.split(':', 1)[0]}'."
    # An @ in the password splits the URL in the wrong place, and the driver then
    # reports the rest of the password as a host name.
    if connection_string.partition("://")[2].count("@") > 1:
        return _BAD_URL
    message = str(getattr(error, "orig", None) or error).strip().split("\n")[0]
    try:
        password = sa.engine.make_url(connection_string).password
    except Exception:
        password = None
    # Replacing a very short password would garble ordinary words; drivers do not
    # print passwords, so this is a second line of defense.
    if password and len(str(password)) >= 4:
        message = message.replace(str(password), "***")
    return message or type(error).__name__


def _require_sqlite_file(url: sa.engine.URL) -> None:
    """SQLite creates a missing file on connection, which would hide a mistyped path."""
    path = url.database
    if url.get_backend_name() != "sqlite" or not path or path == ":memory:" or path.startswith("file:"):
        # A file: URI can ask SQLite to create the file.
        if path and path.startswith("file:"):
            raise ValueError("SQLite file: URIs are not supported; use a plain path")
        return
    if not Path(path).is_file():
        raise FileNotFoundError(f"SQLite file not found: {path}")


class SchemaAnalyzer:
    """Read the structure of a SQLite or PostgreSQL database."""
    
    def __init__(self):
        self.entity_patterns = {
            EntityType.USER: ['user', 'account', 'member', 'auth', 'profile'],
            EntityType.CUSTOMER: ['customer', 'client', 'buyer', 'consumer'],
            EntityType.PRODUCT: ['product', 'item', 'goods', 'catalog', 'sku'],
            EntityType.ORDER: ['order', 'purchase', 'transaction', 'cart', 'checkout'],
            EntityType.REVIEW: ['review', 'rating', 'comment', 'feedback', 'testimonial'],
            EntityType.CATEGORY: ['category', 'tag', 'type', 'classification', 'group'],
            EntityType.INVENTORY: ['inventory', 'stock', 'warehouse', 'supply'],
            EntityType.PAYMENT: ['payment', 'billing', 'invoice', 'charge', 'transaction'],
            EntityType.SHIPPING: ['shipping', 'delivery', 'fulfillment', 'address'],
            EntityType.ANALYTICS: ['analytics', 'metrics', 'stats', 'log', 'event']
        }
    
    async def analyze_production_schema(self, connection_string: str,
                                         metadata_only: bool = False,
                                         schema: Optional[str] = None,
                                         timeout: Optional[int] = None) -> SchemaInfo:
        """Auto-discover tables, relationships, constraints, data patterns.

        When metadata_only=True, only the SQLAlchemy inspector (schema
        reflection: get_table_names, get_columns, get_pk_constraint,
        get_foreign_keys) is used to describe structure. No SELECT is
        issued against any table's row data: sample values are skipped,
        row counts are left as None (unknown), and data-derived business
        rule detection is skipped entirely. PII column flagging still runs,
        since it is a pure column-name heuristic.

        schema names a database schema other than the default one, and
        timeout limits how many seconds connecting may take.
        """
        engine = None
        try:
            url = sa.engine.make_url(connection_string)
            if url.drivername == "postgresql":
                # SQLAlchemy 2.1 changed which driver this means; we install psycopg2.
                url = url.set(drivername="postgresql+psycopg2")
            _require_sqlite_file(url)
            options = {}
            if timeout and url.get_backend_name() == "postgresql":
                options["connect_args"] = {"connect_timeout": timeout}
            engine = sa.create_engine(url, pool_pre_ping=True, **options)
            inspector = inspect(engine)

            # Get database name
            db_name = engine.url.database or "unknown"
            if engine.dialect.name == "sqlite":
                # SQLite's name is a file path. Generated files get shared, so keep only the file name.
                db_name = re.split(r"[\\/]", db_name)[-1]

            left_out = self._tables_to_leave_out(engine, schema or inspector.default_schema_name)
            table_names = [name for name in inspector.get_table_names(schema=schema) if name not in left_out]

            tasks = [
                self._analyze_table(engine, inspector, table_name, metadata_only, schema)
                for table_name in table_names
            ]

            tables = await asyncio.gather(*tasks)
            skipped = [name for name, table in zip(table_names, tables) if table is None]
            tables = [t for t in tables if t is not None]

            if engine.dialect.name == "sqlite":
                _match_case(tables)

            # Detect relationships
            relationships = self._detect_relationships(tables)

            # Infer business rules from sample data (skipped in metadata_only mode)
            business_rules = await self._detect_business_rules(engine, tables, metadata_only, schema)

            # Name-based PII flagging - structural only, safe in any mode
            pii_columns = self._detect_pii_columns(tables)

            return SchemaInfo(
                database_name=db_name,
                tables=tables,
                relationships=relationships,
                business_rules=business_rules,
                analysis_metadata={
                    'total_tables': len(table_names),
                    'analyzed_tables': len(tables),
                    'skipped_tables': skipped,
                    'analysis_type': 'rapid_production',
                    'metadata_only': metadata_only,
                    'dialect': engine.dialect.name,
                    'schema': schema,
                    'notes': [f"{name}: left out, {reason}" for name, reason in sorted(left_out.items())],
                    'other_schemas': [] if tables else self._schemas_with_tables(inspector, schema),
                },
                pii_columns=pii_columns,
            )

        except Exception as e:
            # An empty schema carrying the reason; see discovery_problem().
            return SchemaInfo(
                database_name="error_fallback",
                tables=[],
                relationships=[],
                business_rules=[],
                analysis_metadata={'error': _describe_error(e, connection_string), 'fallback_mode': True}
            )
        finally:
            if engine is not None:
                engine.dispose()
    
    @staticmethod
    def _schemas_with_tables(inspector, current: Optional[str]) -> List[str]:
        if inspector.dialect.name == "sqlite":
            return []
        names = [name for name in inspector.get_schema_names()
                 if name not in ("information_schema", current or inspector.default_schema_name)]
        return [name for name in names if inspector.get_table_names(schema=name)]

    async def _analyze_table(self, engine: sa.Engine, inspector, table_name: str,
                              metadata_only: bool = False, schema: Optional[str] = None) -> Optional[Table]:
        """Describe one table, or return None if it cannot be read.

        metadata_only=True skips the one query against row data, the row
        count, which is then None (unknown).
        """
        try:
            primary_key = inspector.get_pk_constraint(table_name, schema=schema).get("constrained_columns") or []
            foreign_keys = [
                ForeignKey(
                    list(key["constrained_columns"]),
                    # A key into another schema is named in full, so that it cannot
                    # be mistaken for a table of the same name in this one.
                    key["referred_table"] if key.get("referred_schema") in (None, schema)
                    else f"{key['referred_schema']}.{key['referred_table']}",
                    list(key["referred_columns"]))
                for key in inspector.get_foreign_keys(table_name, schema=schema)
                if key["constrained_columns"]
            ]
            unique_sets = [list(u["column_names"]) for u in inspector.get_unique_constraints(table_name, schema=schema)]
            notes = []
            for unique in [*inspector.get_unique_constraints(table_name, schema=schema),
                           *(inspector.get_indexes(table_name, schema=schema)
                             if engine.dialect.name == "postgresql" else [])]:
                if (unique.get("dialect_options") or {}).get("postgresql_nulls_not_distinct"):
                    note = f"{unique['name']} allows only one null, which is not taken into account"
                    if note not in notes:
                        notes.append(note)
            for names, expression in self._unique_indexes(engine, inspector, table_name, schema):
                if names is None:
                    notes.append(f"the unique index on {expression} is not taken into account")
                elif names not in unique_sets:
                    unique_sets.append(names)
            notes += self._postgresql_notes(engine, table_name, schema)
            try:
                checks = len(inspector.get_check_constraints(table_name, schema=schema))
            except NotImplementedError:
                checks = 0

            declared_types = self._postgresql_types(engine, table_name, schema)
            in_foreign_keys = {name for key in foreign_keys for name in key.columns}
            columns = []
            for info in inspector.get_columns(table_name, schema=schema):
                constraints = []
                if info.get("nullable") is False:
                    constraints.append(ConstraintType.NOT_NULL)
                if info["name"] in primary_key:
                    constraints.append(ConstraintType.PRIMARY_KEY)
                if info["name"] in in_foreign_keys:
                    constraints.append(ConstraintType.FOREIGN_KEY)
                if [info["name"]] in unique_sets:
                    constraints.append(ConstraintType.UNIQUE)
                column = _column_of_type(info["name"], info["type"])
                if info["name"] in declared_types and type(info["type"]).__name__ in ("DOMAIN", "NullType"):
                    # SQLAlchemy loses the length of a domain, and the names of types it does not know.
                    column = Column(name=info["name"], data_type=declared_types[info["name"]])
                # SQLite reports key columns as nullable unless told otherwise.
                column.nullable = info.get("nullable", True) and info["name"] not in primary_key
                column.default = info.get("default")
                column.constraints = constraints
                column.generated = bool(info.get("computed"))
                column.identity_always = bool((info.get("identity") or {}).get("always"))
                columns.append(column)

            return Table(
                name=table_name,
                columns=columns,
                row_count=None if metadata_only else await self._count_rows(engine, table_name, schema),
                entity_type=self.identify_entity_types([table_name])[table_name],
                foreign_key_sets=foreign_keys,
                unique_sets=unique_sets,
                check_constraints=checks,
                notes=notes,
            )
        except Exception:
            return None

    @staticmethod
    def _tables_to_leave_out(engine: sa.Engine, schema: Optional[str]) -> Dict[str, str]:
        """Tables that hold another table's data, with the reason they get no generator."""
        with engine.connect() as conn:
            if engine.dialect.name == "postgresql":
                rows = conn.execute(sa.text(
                    "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE c.relispartition AND c.relkind IN ('r', 'p') AND n.nspname = :schema"), {"schema": schema})
                return {row[0]: "a partition is filled through its parent table" for row in rows}
            if engine.dialect.name == "sqlite":
                everything = {row[0]: row[1] or "" for row in conn.execute(
                    sa.text("SELECT name, sql FROM sqlite_master WHERE type = 'table'"))}
                virtual = [name for name, sql in everything.items()
                           if re.match(r"\s*CREATE\s+VIRTUAL\s", sql, re.IGNORECASE)]
                shadows = [f"{name}_{part}" for name in virtual for part in (
                    "data", "idx", "content", "docsize", "config", "segments", "segdir", "stat",
                    "node", "parent", "rowid")]
                return {name: "it belongs to a virtual table, which this tool does not support"
                        for name in [*virtual, *shadows] if name in everything}
        return {}

    @staticmethod
    def _unique_indexes(engine: sa.Engine, inspector, table_name: str, schema: Optional[str]):
        """(column names, None) for each unique index, or (None, expression) if it cannot be followed.

        Partial indexes count as full ones, and lower(x) as x, because values are
        kept apart without regard to case. Both are stricter than needed.
        """
        found = []
        if engine.dialect.name == "sqlite":
            # SQLAlchemy overlooks some of SQLite's unique constraints and all of
            # its expression indexes, so ask SQLite.
            with engine.connect() as conn:
                indexes = conn.execute(sa.text(
                    "SELECT l.name, m.sql FROM pragma_index_list(:name) l "
                    "LEFT JOIN sqlite_master m ON m.type = 'index' AND m.name = l.name "
                    "WHERE l.\"unique\" = 1 ORDER BY l.name"), {"name": table_name}).all()
                for name, sql in indexes:
                    parts = [row[0] for row in conn.execute(sa.text(
                        "SELECT name FROM pragma_index_xinfo(:name) WHERE key = 1 ORDER BY seqno"), {"name": name})]
                    if None in parts:
                        inside = re.search(r"\sON\s.*?\((.*)\)\s*(?:WHERE.*)?$", sql or "", re.I | re.S)
                        parts = [part.strip() for part in re.split(
                            r",(?![^(]*\))", inside.group(1) if inside else "an expression")]
                    found.append(parts)
        else:
            for index in inspector.get_indexes(table_name, schema=schema):
                if index.get("unique"):
                    found.append([part or "" for part in index.get("expressions") or index["column_names"]])
        columns = {column["name"].lower(): column["name"] for column in inspector.get_columns(table_name, schema=schema)}
        result = []
        for parts in found:
            names = []
            for part in parts:
                simple = re.fullmatch(r"(?:lower|upper)\(\(?\"?([^\"():]+)\"?\)?(?:::[\w ]+)?\)", part.strip(), re.I)
                names.append(columns.get((simple.group(1) if simple else part).strip().strip('"').lower()))
            result.append((names, None) if all(names) else (None, ", ".join(parts)))
        return result

    @staticmethod
    def _postgresql_notes(engine: sa.Engine, table_name: str, schema: Optional[str]) -> List[str]:
        """Rules that generated rows may break, which only PostgreSQL has."""
        if engine.dialect.name != "postgresql":
            return []
        name = engine.dialect.identifier_preparer.format_table(sa.table(table_name, schema=schema))
        notes = []
        with engine.connect() as conn:
            if conn.execute(sa.text("SELECT relkind = 'p' FROM pg_class WHERE oid = to_regclass(:name)"),
                            {"name": name}).scalar():
                notes.append("it is partitioned, and rows outside its partitions will be refused")
            if conn.execute(sa.text("SELECT count(*) FROM pg_constraint WHERE contype = 'x' "
                                    "AND conrelid = to_regclass(:name)"), {"name": name}).scalar():
                notes.append("its exclusion constraint is not taken into account")
            checked = [row[0] for row in conn.execute(sa.text(
                "SELECT DISTINCT a.attname FROM pg_attribute a JOIN pg_constraint k ON k.contypid = a.atttypid "
                "WHERE a.attrelid = to_regclass(:name) AND k.contype = 'c' AND a.attnum > 0 ORDER BY 1"),
                {"name": name})]
            if checked:
                notes.append(f"the CHECK rule of the domain used by {', '.join(checked)} is not taken into account")
        return notes

    @staticmethod
    def _postgresql_types(engine: sa.Engine, table_name: str, schema: Optional[str]) -> Dict[str, str]:
        """Column types as PostgreSQL writes them, with domains replaced by what they are based on."""
        if engine.dialect.name != "postgresql":
            return {}
        name = engine.dialect.identifier_preparer.format_table(sa.table(table_name, schema=schema))
        with engine.connect() as conn:
            rows = conn.execute(sa.text(
                "SELECT a.attname, CASE WHEN t.typtype = 'd' THEN format_type(t.typbasetype, t.typtypmod) "
                "ELSE format_type(a.atttypid, a.atttypmod) END "
                "FROM pg_attribute a JOIN pg_type t ON t.oid = a.atttypid "
                "WHERE a.attrelid = to_regclass(:name) AND a.attnum > 0 AND NOT a.attisdropped"), {"name": name})
            return {row[0]: row[1] for row in rows}

    async def _count_rows(self, engine: sa.Engine, table_name: str, schema: Optional[str]) -> Optional[int]:
        """Number of rows; PostgreSQL's own estimate where it has one, since counting reads the whole table."""
        table = sa.table(table_name, schema=schema)
        try:
            with engine.connect() as conn:
                if engine.dialect.name == "postgresql":
                    estimate = conn.execute(
                        sa.text("SELECT reltuples FROM pg_class WHERE oid = to_regclass(:name)"),
                        {"name": engine.dialect.identifier_preparer.format_table(table)},
                    ).scalar()
                    if estimate is not None and estimate > 10_000:
                        return int(estimate)
                return conn.execute(sa.select(sa.func.count()).select_from(table)).scalar()
        except sa.exc.SQLAlchemyError:
            return None

    def identify_entity_types(self, table_names: List[str]) -> Dict[str, EntityType]:
        """Classify tables as users, products, orders, reviews, etc."""
        classifications = {}
        
        for table_name in table_names:
            table_lower = table_name.lower()
            best_match = EntityType.UNKNOWN
            max_score = 0
            
            for entity_type, patterns in self.entity_patterns.items():
                score = 0
                for pattern in patterns:
                    if pattern in table_lower:
                        score += len(pattern) / len(table_lower)
                
                if score > max_score:
                    max_score = score
                    best_match = entity_type
            
            classifications[table_name] = best_match
        
        return classifications
    
    def _detect_relationships(self, tables: List[Table]) -> List[Relationship]:
        """One relationship for each foreign key; a composite key is shown by its first column."""
        return [
            Relationship(
                from_table=table.name,
                to_table=key.to_table,
                from_column=key.columns[0],
                to_column=key.to_columns[0],
                relationship_type="many_to_one",
                strength=1.0,
                # One null is enough to leave a whole reference out.
                required=not {c.name for c in table.columns if c.nullable} & set(key.columns),
            )
            for table in tables for key in table.foreign_key_sets
        ]

    def _detect_pii_columns(self, tables: List[Table]) -> List[PIIColumn]:
        """Flag likely-PII columns purely from their names.

        No row data is inspected, so this runs safely in metadata_only
        mode as well as full analysis mode. See PII_NAME_PATTERNS for the
        keyword list and documented judgment calls.
        """
        found = []
        for table in tables:
            for column in table.columns:
                category = classify_column_pii(column.name)
                if category is not None:
                    found.append(PIIColumn(table=table.name, column=column.name, category=category))
        return found

    async def _detect_business_rules(self, engine: sa.Engine, tables: List[Table],
                                      metadata_only: bool = False,
                                      schema: Optional[str] = None) -> List[BusinessRule]:
        """Infer constraints and patterns from existing data.

        metadata_only=True skips this entirely - it is purely data-derived
        (SELECT * LIMIT 100), so no SQL is issued against table data.
        """
        rules = []

        if metadata_only:
            return rules

        for table in tables[:5]:  # Limit for rapid analysis
            try:
                # Sample data for pattern detection
                with engine.connect() as conn:
                    query = sa.select(*(sa.column(c.name) for c in table.columns)).select_from(
                        sa.table(table.name, schema=schema)).limit(100)
                    df = pd.read_sql(query, conn)
                    
                    if not df.empty:
                        rules.extend(self._analyze_data_patterns(table, df))
                        
            except Exception:
                continue
        
        return rules
    
    @staticmethod
    def _looks_like_phone_number(value) -> bool:
        """True for text made only of phone punctuation and 10 to 15 digits, excluding dates."""
        if not isinstance(value, str):
            return False
        value = value.strip()
        if re.match(r'\d{4}-\d{2}-\d{2}', value) or not re.fullmatch(r'\+?[\d\s().-]+', value):
            return False
        return 10 <= sum(ch.isdigit() for ch in value) <= 15

    def _analyze_data_patterns(self, table: Table, df: pd.DataFrame) -> List[BusinessRule]:
        """Analyze DataFrame to detect business rules."""
        rules = []

        # Keys identify rows. Their values say nothing about what a column means.
        key_columns = {c.name for c in table.columns if c.is_primary_key or c.is_foreign_key}

        for column in df.columns:
            if column in key_columns:
                continue

            col_data = df[column].dropna()
            if len(col_data) < 10:
                continue
                
            # Email pattern detection
            if any(re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', str(val)) for val in col_data.head()):
                rules.append(BusinessRule.create(
                    f"Column {column} contains email addresses",
                    "format",
                    [column],
                    confidence=0.9
                ))
            
            # Phone pattern detection
            if all(self._looks_like_phone_number(val) for val in col_data.head()):
                rules.append(BusinessRule.create(
                    f"Column {column} contains phone numbers",
                    "format",
                    [column],
                    confidence=0.8
                ))
            
            # Numeric range detection
            if df[column].dtype in ['int64', 'float64']:
                min_val, max_val = col_data.min(), col_data.max()
                if min_val >= 0 and max_val <= 100:
                    rules.append(BusinessRule.create(
                        f"Sampled values of {column} fall between 0 and 100",
                        "range",
                        [column],
                        confidence=0.7
                    ))
        
        return rules