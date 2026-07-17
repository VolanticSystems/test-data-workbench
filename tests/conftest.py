"""Shared fixtures for the test suite."""

import pytest
from test_data_workbench.core.models import (
    SchemaInfo, Table, Column, Relationship, BusinessRule,
    EntityType, ConstraintType, GeneratorConfig, ScenarioConfig,
    AdaptationResult, ValidationResult, DemoScenario, DemoStatus,
)
from test_data_workbench.core.feature_flags import FeatureFlags
from test_data_workbench.core.defensive_manager import DefensiveGeneratorManager


# ---------------------------------------------------------------------------
# Schema / Table fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def user_table():
    """Minimal users table."""
    return Table(
        name="users",
        columns=[
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("username", "varchar(50)", False),
            Column("email", "varchar(100)", False),
            Column("first_name", "varchar(50)", True),
            Column("last_name", "varchar(50)", True),
            Column("created_at", "timestamp", False),
        ],
        row_count=1000,
        entity_type=EntityType.USER,
    )


@pytest.fixture
def product_table():
    """Minimal products table."""
    return Table(
        name="products",
        columns=[
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("name", "varchar(200)", False),
            Column("description", "text", True),
            Column("price", "decimal(10,2)", False),
            Column("category_id", "integer", True, constraints=[ConstraintType.FOREIGN_KEY]),
            Column("created_at", "timestamp", False),
        ],
        row_count=5000,
        entity_type=EntityType.PRODUCT,
    )


@pytest.fixture
def order_table():
    """Minimal orders table with foreign keys."""
    return Table(
        name="orders",
        columns=[
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("user_id", "integer", False, constraints=[ConstraintType.FOREIGN_KEY]),
            Column("total", "decimal(10,2)", False),
            Column("status", "varchar(20)", False),
            Column("created_at", "timestamp", False),
        ],
        row_count=15000,
        entity_type=EntityType.ORDER,
    )


@pytest.fixture
def review_table():
    """Reviews table with foreign keys."""
    return Table(
        name="reviews",
        columns=[
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("user_id", "integer", False, constraints=[ConstraintType.FOREIGN_KEY]),
            Column("product_id", "integer", False, constraints=[ConstraintType.FOREIGN_KEY]),
            Column("rating", "integer", False),
            Column("comment", "text", True),
        ],
        row_count=3000,
        entity_type=EntityType.REVIEW,
    )


@pytest.fixture
def sample_relationships():
    """Relationships between the standard test tables."""
    return [
        Relationship("orders", "users", "user_id", "id", "many_to_one", 0.9),
        Relationship("reviews", "users", "user_id", "id", "many_to_one", 0.9),
        Relationship("reviews", "products", "product_id", "id", "many_to_one", 0.9),
        Relationship("products", "categories", "category_id", "id", "many_to_one", 0.8),
    ]


@pytest.fixture
def sample_business_rules():
    """Common business rules."""
    return [
        BusinessRule.create("Column email contains email addresses", "format", ["email"], 0.9),
        BusinessRule.create("Column price appears to be non-negative", "range", ["price"], 0.85),
    ]


@pytest.fixture
def demo_schema(user_table, product_table, order_table, sample_relationships, sample_business_rules):
    """Full demo schema with tables, relationships, and rules."""
    return SchemaInfo(
        database_name="test_ecommerce",
        tables=[user_table, product_table, order_table],
        relationships=sample_relationships,
        business_rules=sample_business_rules,
    )


@pytest.fixture
def minimal_schema():
    """Bare-bones schema with no relationships or rules."""
    return SchemaInfo(
        database_name="minimal_db",
        tables=[
            Table("things", [Column("id", "integer", False), Column("name", "varchar(50)")]),
        ],
        relationships=[],
        business_rules=[],
    )


@pytest.fixture
def empty_schema():
    """Schema with zero tables."""
    return SchemaInfo(
        database_name="empty_db",
        tables=[],
        relationships=[],
        business_rules=[],
    )


# ---------------------------------------------------------------------------
# Feature flags / managers
# ---------------------------------------------------------------------------

@pytest.fixture
def feature_flags():
    """Default feature flags."""
    return FeatureFlags()


@pytest.fixture
def safe_mode_flags():
    """Safe-mode feature flags."""
    return FeatureFlags.safe_mode()


@pytest.fixture
def defensive_manager(feature_flags):
    """DefensiveGeneratorManager with default flags."""
    return DefensiveGeneratorManager(feature_flags)
