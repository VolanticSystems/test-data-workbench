"""Tests for PII column flagging (name-based heuristic).

Detection is purely name-based (see PII_NAME_PATTERNS in
adaptation/schema_analyzer.py) - it needs no row data, so it works
identically whether or not metadata_only=True was used for the rest of
the analysis.
"""

import pytest

from test_data_workbench.adaptation.schema_analyzer import (
    SchemaAnalyzer,
    classify_column_pii,
)
from test_data_workbench.core.models import Table, Column


# ---------------------------------------------------------------------------
# Unit tests: classify_column_pii (pure function, no DB, no SchemaAnalyzer)
# ---------------------------------------------------------------------------

class TestClassifyColumnPII:

    @pytest.mark.parametrize("column_name,expected_category", [
        ("email", "email"),
        ("user_email", "email"),
        ("email_address", "email"),
        ("Email", "email"),
        ("first_name", "name"),
        ("last_name", "name"),
        ("full_name", "name"),
        ("customerFirstName", "name"),
        ("phone", "phone"),
        ("phone_number", "phone"),
        ("home_phone", "phone"),
        ("ssn", "ssn"),
        ("SSN", "ssn"),
        ("social_security_number", "ssn"),
        ("address", "address"),
        ("street_address", "address"),
        ("street", "address"),
        ("city", "address"),
        ("zip", "address"),
        ("zip_code", "address"),
        ("postal_code", "address"),
        ("dob", "dob"),
        ("date_of_birth", "dob"),
        ("birth_date", "dob"),
        ("credit_card_number", "financial"),
        ("card_number", "financial"),
        ("cvv", "financial"),
        ("iban", "financial"),
        ("ip_address", "ip_address"),
        ("client_ip", "ip_address"),
        ("passport_number", "passport"),
        ("license_number", "license"),
        ("driver_license", "license"),
    ])
    def test_flags_expected_category(self, column_name, expected_category):
        assert classify_column_pii(column_name) == expected_category

    @pytest.mark.parametrize("column_name", [
        "id",
        "price",
        "status",
        "created_at",
        "updated_at",
        "quantity",
        "sku",
        "description",
        "product_name",
        "category_name",
        "company_name",
        "file_name",
        "username",   # identifier/handle, not a plaintext contact detail
        "name",       # bare "name" is too ambiguous to flag confidently
        "trip_id",    # must not false-positive on "ip" substring
    ])
    def test_does_not_flag_neutral_columns(self, column_name):
        assert classify_column_pii(column_name) is None

    def test_camel_case_columns_are_recognized(self):
        assert classify_column_pii("firstName") == "name"
        assert classify_column_pii("emailAddress") == "email"
        assert classify_column_pii("phoneNumber") == "phone"

    def test_unknown_column_returns_none(self):
        assert classify_column_pii("totally_unrelated_field") is None


# ---------------------------------------------------------------------------
# Integration: SchemaAnalyzer._detect_pii_columns over a full schema
# ---------------------------------------------------------------------------

class TestSchemaAnalyzerPIIDetection:

    @pytest.fixture
    def analyzer(self):
        return SchemaAnalyzer()

    @pytest.fixture
    def mixed_schema_tables(self):
        """A schema with clearly-PII, borderline, and neutral columns
        spread across two tables, matching the task's required coverage:
        email, ssn, address, and neutral columns (id, price, status)."""
        return [
            Table("users", [
                Column("id", "integer"),
                Column("email", "varchar(100)"),
                Column("ssn", "varchar(11)"),
                Column("street_address", "varchar(200)"),
                Column("username", "varchar(50)"),
                Column("status", "varchar(20)"),
            ]),
            Table("orders", [
                Column("id", "integer"),
                Column("price", "decimal(10,2)"),
                Column("status", "varchar(20)"),
            ]),
        ]

    def test_flags_email_ssn_and_address(self, analyzer, mixed_schema_tables):
        pii = analyzer._detect_pii_columns(mixed_schema_tables)
        flagged = {(p.table, p.column): p.category for p in pii}

        assert flagged[("users", "email")] == "email"
        assert flagged[("users", "ssn")] == "ssn"
        assert flagged[("users", "street_address")] == "address"

    def test_does_not_flag_neutral_or_borderline_columns(self, analyzer, mixed_schema_tables):
        pii = analyzer._detect_pii_columns(mixed_schema_tables)
        flagged_columns = {(p.table, p.column) for p in pii}

        assert ("users", "id") not in flagged_columns
        assert ("users", "status") not in flagged_columns
        assert ("users", "username") not in flagged_columns
        assert ("orders", "id") not in flagged_columns
        assert ("orders", "price") not in flagged_columns
        assert ("orders", "status") not in flagged_columns

    def test_exact_count_of_flagged_columns(self, analyzer, mixed_schema_tables):
        pii = analyzer._detect_pii_columns(mixed_schema_tables)
        # Only email, ssn, and street_address should be flagged - everything
        # else in the fixture is neutral or a documented exclusion.
        assert len(pii) == 3

    def test_returns_pii_column_objects_with_table_column_category(self, analyzer, mixed_schema_tables):
        pii = analyzer._detect_pii_columns(mixed_schema_tables)
        assert pii
        for entry in pii:
            assert entry.table in {"users", "orders"}
            assert isinstance(entry.column, str)
            assert isinstance(entry.category, str)

    def test_empty_tables_list_returns_empty(self, analyzer):
        assert analyzer._detect_pii_columns([]) == []

    def test_table_with_no_pii_columns_returns_empty(self, analyzer):
        neutral_table = Table("products", [
            Column("id", "integer"),
            Column("price", "decimal(10,2)"),
            Column("quantity", "integer"),
        ])
        assert analyzer._detect_pii_columns([neutral_table]) == []

    def test_works_without_any_database_access(self, analyzer, mixed_schema_tables):
        """PII detection is purely name-based - no engine, connection, or
        row data is touched, so it works even when the rest of an
        analysis runs in metadata_only mode."""
        pii = analyzer._detect_pii_columns(mixed_schema_tables)
        assert any(p.category == "email" for p in pii)


# ---------------------------------------------------------------------------
# End-to-end: analyze_production_schema surfaces pii_columns on SchemaInfo
# ---------------------------------------------------------------------------

class TestSchemaInfoPIIColumnsIntegration:

    @pytest.mark.asyncio
    async def test_metadata_only_analysis_still_flags_pii(self, tmp_path):
        """PII flagging must not be skipped by metadata_only=True - it
        needs no row data in the first place."""
        import sqlite3

        db_path = tmp_path / "pii.db"
        conn = sqlite3.connect(str(db_path))
        try:
            conn.executescript(
                """
                CREATE TABLE customers (
                    id INTEGER PRIMARY KEY,
                    email TEXT NOT NULL,
                    ssn TEXT,
                    status TEXT
                );
                """
            )
            conn.commit()
        finally:
            conn.close()

        analyzer = SchemaAnalyzer()
        schema_info = await analyzer.analyze_production_schema(
            f"sqlite:///{db_path}", metadata_only=True
        )

        flagged = {(p.table, p.column): p.category for p in schema_info.pii_columns}
        assert flagged[("customers", "email")] == "email"
        assert flagged[("customers", "ssn")] == "ssn"
        assert ("customers", "id") not in flagged
        assert ("customers", "status") not in flagged
