"""Tests for adaptation.constraint_check - the lightweight post-generation
constraint validator (primary-key uniqueness, not-null, foreign-key
range) and the sample-dataset helper that feeds it during ``tdw deploy``.
"""

import pytest

from test_data_workbench.adaptation.constraint_check import (
    ConstraintCheckResult, check_constraints, generate_sample_dataset,
)
from test_data_workbench.adaptation.generator_factory import GeneratorFactory
from test_data_workbench.core.models import (
    Column, ConstraintType, EntityType, Relationship, SchemaInfo, Table,
)


# ---------------------------------------------------------------------------
# ConstraintCheckResult
# ---------------------------------------------------------------------------

class TestConstraintCheckResult:

    def test_summary_line_all_passed(self):
        result = ConstraintCheckResult(checks_passed=5, checks_failed=0)
        assert result.summary_line() == "Constraint check: 5 checks passed"

    def test_summary_line_with_failures(self):
        result = ConstraintCheckResult(checks_passed=3, checks_failed=2)
        summary = result.summary_line()
        assert "3 checks passed" in summary
        assert "2 failed" in summary

    def test_all_passed_property(self):
        assert ConstraintCheckResult(checks_passed=4, checks_failed=0).all_passed
        assert not ConstraintCheckResult(checks_passed=4, checks_failed=1).all_passed

    def test_total_checks(self):
        assert ConstraintCheckResult(checks_passed=3, checks_failed=2).total_checks == 5


# ---------------------------------------------------------------------------
# check_constraints - direct dataset checks (unit-level)
# ---------------------------------------------------------------------------

class TestCheckConstraints:

    @pytest.fixture
    def users_table(self):
        return Table(
            name="users",
            columns=[
                Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
                Column("email", "varchar(100)", False),
                Column("nickname", "varchar(50)", True),
            ],
            entity_type=EntityType.USER,
        )

    @pytest.fixture
    def orders_table(self):
        return Table(
            name="orders",
            columns=[
                Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
                Column("user_id", "integer", False, constraints=[ConstraintType.FOREIGN_KEY]),
                Column("total", "decimal(10,2)", False),
            ],
            entity_type=EntityType.ORDER,
        )

    @pytest.fixture
    def schema(self, users_table, orders_table):
        return SchemaInfo(
            "test",
            [users_table, orders_table],
            [Relationship("orders", "users", "user_id", "id", "many_to_one", 0.9)],
            [],
        )

    def test_clean_dataset_all_checks_pass(self, schema):
        dataset = {
            "users": [
                {"id": 1, "email": "a@example.com", "nickname": None},
                {"id": 2, "email": "b@example.com", "nickname": "bee"},
            ],
            "orders": [
                {"id": 1, "user_id": 1, "total": 10.0},
                {"id": 2, "user_id": 2, "total": 20.0},
            ],
        }
        result = check_constraints(schema, dataset)
        assert result.all_passed
        assert result.checks_failed == 0
        assert result.checks_passed > 0

    def test_detects_duplicate_primary_key(self, schema):
        dataset = {
            "users": [
                {"id": 1, "email": "a@example.com"},
                {"id": 1, "email": "b@example.com"},  # duplicate id
            ],
            "orders": [],
        }
        result = check_constraints(schema, dataset)
        assert not result.all_passed
        assert any("duplicate" in v.lower() for v in result.violations)

    def test_detects_missing_not_null_value(self, schema):
        dataset = {
            "users": [
                {"id": 1, "email": None},  # email is not nullable
            ],
            "orders": [],
        }
        result = check_constraints(schema, dataset)
        assert not result.all_passed
        assert any("users.email" in v for v in result.violations)

    def test_detects_foreign_key_out_of_range(self, schema):
        dataset = {
            "users": [{"id": 1, "email": "a@example.com"}],
            "orders": [{"id": 1, "user_id": 999, "total": 10.0}],  # no user 999
        }
        result = check_constraints(schema, dataset)
        assert not result.all_passed
        assert any("orders.user_id" in v for v in result.violations)

    def test_missing_table_in_dataset_is_skipped_not_failed(self, schema):
        """A table absent from the dataset shouldn't produce failing
        checks - there's nothing to check, so it's simply skipped."""
        dataset = {"users": [{"id": 1, "email": "a@example.com"}]}  # no 'orders' key
        result = check_constraints(schema, dataset)
        assert result.checks_failed == 0

    def test_empty_dataset_produces_zero_checks(self, schema):
        result = check_constraints(schema, {})
        assert result.total_checks == 0
        assert result.all_passed  # vacuously true

    def test_null_primary_key_values_do_not_count_as_duplicates(self, schema):
        """Two None ids shouldn't be reported as a "duplicate" primary
        key - null PK values are a not-null violation, not a uniqueness
        one, and would otherwise produce a nonsensical double-count."""
        dataset = {
            "users": [
                {"id": None, "email": "a@example.com"},
                {"id": None, "email": "b@example.com"},
            ],
            "orders": [],
        }
        result = check_constraints(schema, dataset)
        assert not any("duplicate" in v.lower() for v in result.violations)


# ---------------------------------------------------------------------------
# generate_sample_dataset - execution-level (real generated code)
# ---------------------------------------------------------------------------

class TestGenerateSampleDataset:

    @pytest.fixture
    def factory(self):
        return GeneratorFactory()

    def test_wires_up_foreign_keys_so_all_checks_pass(
        self, factory, user_table, product_table, order_table, review_table
    ):
        """Order/review generators accept ``reference_data``; when
        properly threaded with real parent ids (as generate_sample_dataset
        does), the resulting dataset should satisfy every discoverable
        constraint - PK uniqueness, not-null, and FK range - end to end,
        by actually executing the generated code."""
        schema = SchemaInfo(
            "test",
            [user_table, product_table, order_table, review_table],
            [
                Relationship("orders", "users", "user_id", "id", "many_to_one", 0.9),
                Relationship("reviews", "users", "user_id", "id", "many_to_one", 0.9),
                Relationship("reviews", "products", "product_id", "id", "many_to_one", 0.9),
            ],
            [],
        )
        generator_set = factory.create_generators_from_schema(schema)
        dataset = generate_sample_dataset(schema, generator_set.generators)

        assert set(dataset) == {"users", "products", "orders", "reviews"}
        for records in dataset.values():
            assert len(records) > 0

        result = check_constraints(schema, dataset)
        assert result.all_passed, result.violations
        assert result.checks_passed > 0

    def test_missing_generator_code_yields_empty_dataset(self, factory, user_table):
        schema = SchemaInfo("test", [user_table], [], [])
        dataset = generate_sample_dataset(schema, {})
        assert dataset == {}

    def test_broken_generator_source_is_skipped_not_raised(self, factory, user_table):
        schema = SchemaInfo("test", [user_table], [], [])
        dataset = generate_sample_dataset(schema, {"users": "this is not valid python ("})
        assert dataset == {}
