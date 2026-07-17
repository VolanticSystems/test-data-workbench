"""Tests for core.models data classes."""

import pytest
from test_data_workbench.core.models import (
    Column, Table, Relationship, BusinessRule, SchemaInfo,
    EntityType, ConstraintType, GeneratorConfig, ScenarioConfig,
    AdaptationResult, ValidationResult, DemoScenario, DemoStatus,
)


# ---------------------------------------------------------------------------
# Column
# ---------------------------------------------------------------------------

class TestColumn:

    def test_basic_creation(self):
        col = Column("id", "integer")
        assert col.name == "id"
        assert col.data_type == "integer"
        assert col.nullable is True
        assert col.default is None
        assert col.max_length is None
        assert col.constraints == []
        assert col.sample_values == []

    def test_is_primary_key(self):
        col = Column("id", "integer", constraints=[ConstraintType.PRIMARY_KEY])
        assert col.is_primary_key is True
        assert col.is_foreign_key is False

    def test_is_foreign_key(self):
        col = Column("user_id", "integer", constraints=[ConstraintType.FOREIGN_KEY])
        assert col.is_primary_key is False
        assert col.is_foreign_key is True

    def test_multiple_constraints(self):
        col = Column("id", "integer", constraints=[
            ConstraintType.PRIMARY_KEY, ConstraintType.NOT_NULL
        ])
        assert col.is_primary_key is True
        assert ConstraintType.NOT_NULL in col.constraints

    def test_nullable_defaults(self):
        col_nullable = Column("optional", "text")
        col_required = Column("required", "text", nullable=False)
        assert col_nullable.nullable is True
        assert col_required.nullable is False

    def test_sample_values_stored(self):
        col = Column("status", "varchar(20)", sample_values=["active", "inactive"])
        assert col.sample_values == ["active", "inactive"]


# ---------------------------------------------------------------------------
# Table
# ---------------------------------------------------------------------------

class TestTable:

    def test_basic_creation(self):
        cols = [Column("id", "integer"), Column("name", "varchar(50)")]
        table = Table("users", cols)
        assert table.name == "users"
        assert len(table.columns) == 2
        assert table.row_count == 0
        assert table.entity_type == EntityType.UNKNOWN

    def test_primary_keys_property(self, user_table):
        pks = user_table.primary_keys
        assert len(pks) == 1
        assert pks[0].name == "id"

    def test_foreign_keys_property(self, order_table):
        fks = order_table.foreign_keys
        assert len(fks) == 1
        assert fks[0].name == "user_id"

    def test_no_primary_keys(self):
        table = Table("loose", [Column("a", "text"), Column("b", "text")])
        assert table.primary_keys == []

    def test_entity_type_assignment(self, user_table, product_table):
        assert user_table.entity_type == EntityType.USER
        assert product_table.entity_type == EntityType.PRODUCT


# ---------------------------------------------------------------------------
# Relationship
# ---------------------------------------------------------------------------

class TestRelationship:

    def test_basic_creation(self):
        rel = Relationship("orders", "users", "user_id", "id", "many_to_one")
        assert rel.from_table == "orders"
        assert rel.to_table == "users"
        assert rel.strength == 1.0

    def test_custom_strength(self):
        rel = Relationship("a", "b", "col_a", "col_b", "one_to_many", strength=0.5)
        assert rel.strength == 0.5


# ---------------------------------------------------------------------------
# BusinessRule
# ---------------------------------------------------------------------------

class TestBusinessRule:

    def test_factory_method(self):
        rule = BusinessRule.create("Email format", "format", ["email"])
        assert rule.description == "Email format"
        assert rule.rule_type == "format"
        assert rule.affected_columns == ["email"]
        assert rule.confidence == 0.8
        assert len(rule.rule_id) == 8

    def test_custom_confidence(self):
        rule = BusinessRule.create("Price range", "range", ["price"], confidence=0.95)
        assert rule.confidence == 0.95

    def test_unique_ids(self):
        r1 = BusinessRule.create("rule1", "format", ["a"])
        r2 = BusinessRule.create("rule2", "format", ["b"])
        assert r1.rule_id != r2.rule_id


# ---------------------------------------------------------------------------
# SchemaInfo
# ---------------------------------------------------------------------------

class TestSchemaInfo:

    def test_entity_types_grouping(self, demo_schema):
        groups = demo_schema.entity_types
        assert EntityType.USER in groups
        assert EntityType.PRODUCT in groups
        assert EntityType.ORDER in groups

    def test_table_names_property(self, demo_schema):
        names = demo_schema.table_names
        assert names == {"users", "products", "orders"}

    def test_get_table_found(self, demo_schema):
        table = demo_schema.get_table("users")
        assert table is not None
        assert table.name == "users"

    def test_get_table_not_found(self, demo_schema):
        assert demo_schema.get_table("nonexistent") is None

    def test_empty_schema(self, empty_schema):
        assert empty_schema.table_names == set()
        assert empty_schema.entity_types == {}
        assert empty_schema.get_table("anything") is None


# ---------------------------------------------------------------------------
# ValidationResult
# ---------------------------------------------------------------------------

class TestValidationResult:

    def test_valid_result(self):
        vr = ValidationResult(valid=True)
        assert vr.valid is True
        assert vr.errors == []
        assert vr.warnings == []

    def test_invalid_result(self):
        vr = ValidationResult(valid=False, errors=["missing field"])
        assert vr.valid is False
        assert len(vr.errors) == 1
