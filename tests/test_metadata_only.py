"""Tests for strict metadata-only schema analysis (metadata_only=True).

These tests attach a SQLAlchemy ``before_cursor_execute`` event listener to
capture every SQL statement actually executed against a real temp SQLite
database during analysis, and assert on what was (and wasn't) run. That's
the only way to *prove* zero-data-access: asserting on the returned
``SchemaInfo`` alone can't rule out that a query was issued and merely
discarded.

Windows note: we build the database via pytest's ``tmp_path`` fixture
rather than ``tempfile.NamedTemporaryFile`` - ``NamedTemporaryFile`` must be
closed before it can be unlinked on Windows (a known footgun in this
project), and ``tmp_path`` sidesteps the whole issue by managing its own
cleanup, matching the existing convention in ``tests/test_cli.py``.
"""

import re
import sqlite3

import pytest
import sqlalchemy as sa
from sqlalchemy import event

from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db_with_data(db_path) -> str:
    """Create a small two-table SQLite database with real row data."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL,
                email TEXT NOT NULL
            );
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                total REAL NOT NULL,
                status TEXT NOT NULL
            );
            """
        )
        for i in range(1, 6):
            conn.execute(
                "INSERT INTO users (id, username, email) VALUES (?, ?, ?)",
                (i, f"user{i}", f"user{i}@example.com"),
            )
        for i in range(1, 4):
            conn.execute(
                "INSERT INTO orders (id, user_id, total, status) VALUES (?, ?, ?, ?)",
                (i, i, 10.0 * i, "pending"),
            )
        conn.commit()
    finally:
        conn.close()
    return f"sqlite:///{db_path}"


class _SqlCapture:
    """Captures every statement executed by any SQLAlchemy Engine while
    attached, across arbitrary engines the code under test creates
    internally (SchemaAnalyzer builds its own engine from a connection
    string - we have no handle to it ahead of time)."""

    def __init__(self):
        self.statements = []

    def __call__(self, conn, cursor, statement, parameters, context, executemany):
        self.statements.append(statement)

    def __enter__(self):
        event.listen(sa.engine.Engine, "before_cursor_execute", self)
        return self

    def __exit__(self, *exc_info):
        event.remove(sa.engine.Engine, "before_cursor_execute", self)


def _select_statements_touching(statements, table_names):
    """Return the subset of statements that are SELECTs reading one of
    ``table_names``. PRAGMA reflection calls (which legitimately mention
    the table name to describe its structure) are excluded, as are
    catalog lookups against sqlite_master."""
    hits = []
    for statement in statements:
        lowered = statement.strip().lower()
        if not lowered.startswith("select"):
            continue
        if "sqlite_master" in lowered or "sqlite_temp_master" in lowered:
            continue
        for name in table_names:
            if re.search(rf'\b{re.escape(name.lower())}\b', lowered):
                hits.append(statement)
                break
    return hits


TABLE_NAMES = ["users", "orders"]


# ---------------------------------------------------------------------------
# metadata_only=True: the strong, portfolio-grade proof
# ---------------------------------------------------------------------------

class TestMetadataOnlyIssuesZeroDataQueries:

    @pytest.mark.asyncio
    async def test_no_select_statements_touch_table_data(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "meta.db")
        analyzer = SchemaAnalyzer()

        with _SqlCapture() as capture:
            schema_info = await analyzer.analyze_production_schema(conn_str, metadata_only=True)

        # Sanity: analysis actually ran and found the tables (a hollow
        # "no queries" result because analysis silently failed would be
        # a false pass, not a real one).
        assert {t.name for t in schema_info.tables} == set(TABLE_NAMES)

        offending = _select_statements_touching(capture.statements, TABLE_NAMES)
        assert offending == [], f"metadata_only=True issued SQL against table data: {offending}"

        # Explicit checks matching the letter of the requirement: no
        # COUNT(*) and no SELECT DISTINCT against the data tables.
        assert not any(
            "count(" in s.lower() and re.search(r'\busers\b|\borders\b', s.lower())
            for s in capture.statements
        )
        assert not any(
            "distinct" in s.lower() and re.search(r'\busers\b|\borders\b', s.lower())
            for s in capture.statements
        )

    @pytest.mark.asyncio
    async def test_row_counts_are_unknown(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "meta2.db")
        analyzer = SchemaAnalyzer()

        schema_info = await analyzer.analyze_production_schema(conn_str, metadata_only=True)

        for table in schema_info.tables:
            assert table.row_count is None

    @pytest.mark.asyncio
    async def test_sample_values_are_empty(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "meta3.db")
        analyzer = SchemaAnalyzer()

        schema_info = await analyzer.analyze_production_schema(conn_str, metadata_only=True)

        for table in schema_info.tables:
            for column in table.columns:
                assert column.sample_values == []

    @pytest.mark.asyncio
    async def test_data_derived_business_rules_are_skipped(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "meta4.db")
        analyzer = SchemaAnalyzer()

        schema_info = await analyzer.analyze_production_schema(conn_str, metadata_only=True)

        # Business rule detection in this codebase is entirely data-derived
        # (samples a dataframe of real rows) - in metadata_only mode there
        # is nothing left to produce rules from.
        assert schema_info.business_rules == []

    @pytest.mark.asyncio
    async def test_structure_is_still_fully_reflected(self, tmp_path):
        """metadata_only must not degrade structural fidelity - columns,
        primary keys, and foreign keys still come from the inspector."""
        conn_str = _make_db_with_data(tmp_path / "meta5.db")
        analyzer = SchemaAnalyzer()

        schema_info = await analyzer.analyze_production_schema(conn_str, metadata_only=True)

        users = schema_info.get_table("users")
        orders = schema_info.get_table("orders")
        assert users is not None and orders is not None

        assert {c.name for c in users.columns} == {"id", "username", "email"}
        assert users.primary_keys and users.primary_keys[0].name == "id"

        assert {c.name for c in orders.columns} == {"id", "user_id", "total", "status"}
        assert orders.foreign_keys and orders.foreign_keys[0].name == "user_id"

    @pytest.mark.asyncio
    async def test_analysis_metadata_flags_metadata_only(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "meta6.db")
        analyzer = SchemaAnalyzer()

        schema_info = await analyzer.analyze_production_schema(conn_str, metadata_only=True)

        assert schema_info.analysis_metadata.get("metadata_only") is True


# ---------------------------------------------------------------------------
# Contrast: default mode DOES read table data (proves the test above has teeth)
# ---------------------------------------------------------------------------

class TestDefaultModeStillReadsTableData:

    @pytest.mark.asyncio
    async def test_default_mode_issues_select_statements_against_tables(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "default.db")
        analyzer = SchemaAnalyzer()

        with _SqlCapture() as capture:
            schema_info = await analyzer.analyze_production_schema(conn_str)  # metadata_only defaults False

        assert {t.name for t in schema_info.tables} == set(TABLE_NAMES)

        offending = _select_statements_touching(capture.statements, TABLE_NAMES)
        assert offending, (
            "expected default (metadata_only=False) mode to issue SELECTs against "
            "table data - if this fails, either behavior changed or the SQL capture "
            "mechanism itself is broken, which would make the metadata_only=True "
            "test above a false pass"
        )

    @pytest.mark.asyncio
    async def test_default_mode_reports_real_row_counts(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "default2.db")
        analyzer = SchemaAnalyzer()

        schema_info = await analyzer.analyze_production_schema(conn_str)

        users = schema_info.get_table("users")
        orders = schema_info.get_table("orders")
        assert users.row_count == 5
        assert orders.row_count == 3

    @pytest.mark.asyncio
    async def test_default_mode_metadata_only_flag_is_false(self, tmp_path):
        conn_str = _make_db_with_data(tmp_path / "default3.db")
        analyzer = SchemaAnalyzer()

        schema_info = await analyzer.analyze_production_schema(conn_str)

        assert schema_info.analysis_metadata.get("metadata_only") is False
