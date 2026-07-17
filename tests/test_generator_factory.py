"""Tests for adaptation.generator_factory."""

import pytest
from test_data_workbench.adaptation.generator_factory import GeneratorFactory, GeneratorSet
from test_data_workbench.core.models import (
    SchemaInfo, Table, Column, Relationship, EntityType, ConstraintType,
    GeneratorConfig,
)


class TestGeneratorFactory:

    @pytest.fixture
    def factory(self):
        return GeneratorFactory()

    # -- create_generators_from_schema --------------------------------------

    def test_creates_generators_for_all_tables(self, factory, demo_schema):
        result = factory.create_generators_from_schema(demo_schema)
        assert isinstance(result, GeneratorSet)
        # Should have a generator for every table
        for table in demo_schema.tables:
            assert table.name in result.generators

    def test_generated_code_compiles(self, factory, demo_schema):
        result = factory.create_generators_from_schema(demo_schema)
        for name, code in result.generators.items():
            compile(code, f"{name}.py", "exec")

    def test_fallback_generators_created(self, factory, demo_schema):
        result = factory.create_generators_from_schema(demo_schema)
        for table in demo_schema.tables:
            assert table.name in result.fallback_generators

    def test_fallback_generators_compile(self, factory, demo_schema):
        result = factory.create_generators_from_schema(demo_schema)
        for name, code in result.fallback_generators.items():
            compile(code, f"{name}_fallback.py", "exec")

    def test_dependencies_tracked(self, factory, demo_schema):
        result = factory.create_generators_from_schema(demo_schema)
        # orders depends on users via relationship
        assert "users" in result.dependencies.get("orders", [])

    def test_configs_created(self, factory, demo_schema):
        result = factory.create_generators_from_schema(demo_schema)
        for table in demo_schema.tables:
            assert table.name in result.configs
            assert isinstance(result.configs[table.name], GeneratorConfig)

    # -- Specialized generators ---------------------------------------------

    def test_user_generator_has_email(self, factory, user_table):
        schema = SchemaInfo("test", [user_table], [], [])
        result = factory.create_generators_from_schema(schema)
        code = result.generators["users"]
        assert "email" in code.lower()
        assert "class" in code

    def test_product_generator_has_price(self, factory, product_table):
        schema = SchemaInfo("test", [product_table], [], [])
        result = factory.create_generators_from_schema(schema)
        code = result.generators["products"]
        assert "price" in code.lower()

    def test_order_generator_has_status(self, factory, order_table):
        schema = SchemaInfo("test", [order_table], [], [])
        result = factory.create_generators_from_schema(schema)
        code = result.generators["orders"]
        assert "status" in code.lower()

    def test_review_generator(self, factory, review_table):
        schema = SchemaInfo("test", [review_table], [], [])
        result = factory.create_generators_from_schema(schema)
        code = result.generators["reviews"]
        assert "rating" in code.lower()

    def test_unknown_entity_gets_generic_generator(self, factory):
        table = Table(
            "widgets",
            [Column("id", "integer", False), Column("data", "text")],
            entity_type=EntityType.UNKNOWN,
        )
        schema = SchemaInfo("test", [table], [], [])
        result = factory.create_generators_from_schema(schema)
        code = result.generators["widgets"]
        assert "class" in code
        assert "generate" in code

    # -- _create_simple_fallback output is valid Python ---------------------

    def test_simple_fallback_is_valid_python(self, factory, user_table):
        code = factory._create_simple_fallback(user_table)
        compile(code, "simple_fallback.py", "exec")
        assert "generate_users" in code

    # -- _to_class_name -----------------------------------------------------

    def test_to_class_name_simple(self, factory):
        assert factory._to_class_name("users") == "Users"

    def test_to_class_name_with_underscores(self, factory):
        assert factory._to_class_name("order_items") == "OrderItems"

    def test_to_class_name_single_word(self, factory):
        assert factory._to_class_name("product") == "Product"

    # -- _infer_reference_table ---------------------------------------------

    def test_infer_reference_table_standard(self, factory):
        assert factory._infer_reference_table("user_id") == "users"

    def test_infer_reference_table_already_plural(self, factory):
        # "address" doesn't end in 's', so 's' is appended
        assert factory._infer_reference_table("address_id") == "addresss" or \
               factory._infer_reference_table("address_id") == "address"

    def test_infer_reference_table_ending_in_s(self, factory):
        # "status" ends in 's', so it stays as-is
        assert factory._infer_reference_table("status_id") == "status"

    def test_infer_reference_table_no_id_suffix(self, factory):
        assert factory._infer_reference_table("category") == "unknown_table"

    # -- _get_column_generator mapping --------------------------------------

    def test_column_generator_email(self, factory):
        col = Column("email", "varchar(100)")
        result = factory._get_column_generator(col)
        assert "email" in result.lower()

    def test_column_generator_phone(self, factory):
        col = Column("phone_number", "varchar(20)")
        result = factory._get_column_generator(col)
        assert "phone" in result.lower()

    def test_column_generator_name(self, factory):
        col = Column("full_name", "varchar(100)")
        result = factory._get_column_generator(col)
        assert "name" in result.lower()

    def test_column_generator_address(self, factory):
        col = Column("address", "text")
        result = factory._get_column_generator(col)
        assert "address" in result.lower()

    def test_column_generator_integer_type(self, factory):
        col = Column("quantity", "integer")
        result = factory._get_column_generator(col)
        assert "random_int" in result

    def test_column_generator_boolean_type(self, factory):
        col = Column("active", "boolean")
        result = factory._get_column_generator(col)
        assert "boolean" in result

    def test_column_generator_default_fallback(self, factory):
        col = Column("mystery_field", "customtype")
        result = factory._get_column_generator(col)
        assert "text" in result.lower()

    # -- Dependency sorting -------------------------------------------------

    def test_sort_by_dependencies_no_relationships(self, factory):
        tables = [
            Table("a", [Column("id", "integer")]),
            Table("b", [Column("id", "integer")]),
        ]
        sorted_tables = factory._sort_by_dependencies(tables, [])
        names = [t.name for t in sorted_tables]
        assert set(names) == {"a", "b"}

    def test_sort_by_dependencies_with_relationship(self, factory):
        tables = [
            Table("orders", [Column("id", "integer")]),
            Table("users", [Column("id", "integer")]),
        ]
        rels = [Relationship("orders", "users", "user_id", "id", "many_to_one")]
        sorted_tables = factory._sort_by_dependencies(tables, rels)
        names = [t.name for t in sorted_tables]
        assert names.index("users") < names.index("orders")

    def test_sort_by_dependencies_cycle(self, factory):
        tables = [
            Table("a", [Column("id", "integer")]),
            Table("b", [Column("id", "integer")]),
        ]
        rels = [
            Relationship("a", "b", "b_id", "id", "many_to_one"),
            Relationship("b", "a", "a_id", "id", "many_to_one"),
        ]
        # Should not infinite-loop
        sorted_tables = factory._sort_by_dependencies(tables, rels)
        assert len(sorted_tables) == 2

    # -- _calculate_dependency_order ----------------------------------------

    def test_calculate_dependency_order(self, factory, sample_relationships):
        order = factory._calculate_dependency_order(sample_relationships)
        assert isinstance(order, list)
        assert len(order) > 0

    def test_calculate_dependency_order_empty(self, factory):
        order = factory._calculate_dependency_order([])
        assert order == []

    # -- build_relationship_handlers ----------------------------------------

    def test_build_relationship_handlers(self, factory, sample_relationships):
        mgr = factory.build_relationship_handlers(sample_relationships)
        assert mgr.relationships == sample_relationships
        assert isinstance(mgr.dependency_order, list)
        assert mgr.reference_cache == {}

    # -- Empty schema -------------------------------------------------------

    def test_empty_schema(self, factory, empty_schema):
        result = factory.create_generators_from_schema(empty_schema)
        assert len(result.generators) == 0
        assert len(result.fallback_generators) == 0
