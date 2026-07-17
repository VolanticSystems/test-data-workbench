"""Execution-level tests for every generator template kind.

test_generator_factory.py only ever does ``compile(code, ..., "exec")`` on
generated source, which checks the code is syntactically valid Python but
never actually calls ``generate()``. That gap let a real bug ship: the
type-based fallback in ``GeneratorFactory._get_column_generator`` emitted
bare ``fake.xxx()`` expressions, but only the user/customer template
defines a module-level ``fake = Faker()``. Every other template (product,
order, review, generic) raised ``NameError: name 'fake' is not defined``
the moment ``generate()`` ran on a column that fell through to the
type-based mapping - which includes almost every integer/decimal/boolean/
date column, i.e. nearly every real table.

These tests exec the generated code for each template kind and actually
call ``generate()``, with and without a seed, so a regression of this kind
fails a test instead of shipping.
"""

import pytest

from test_data_workbench.adaptation.generator_factory import GeneratorFactory
from test_data_workbench.core.models import (
    Column, ConstraintType, EntityType, SchemaInfo, Table,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_generator_class(code: str):
    """Exec generated source in an isolated namespace and return its
    single ``*Generator`` class."""
    namespace: dict = {}
    exec(compile(code, "<generated>", "exec"), namespace)
    matches = [
        value for key, value in namespace.items()
        if key.endswith("Generator") and isinstance(value, type)
    ]
    assert len(matches) == 1, (
        f"expected exactly one *Generator class in generated code, found: "
        f"{[k for k in namespace if k.endswith('Generator')]}"
    )
    return matches[0]


def _non_nullable_columns(table: Table):
    return [col.name for col in table.columns if not col.nullable]


def _assert_valid_records(records, table: Table, expected_count: int):
    assert isinstance(records, list)
    assert len(records) == expected_count
    non_nullable = _non_nullable_columns(table)
    for record in records:
        assert isinstance(record, dict)
        for col_name in non_nullable:
            assert col_name in record, f"missing column '{col_name}' in {record}"
            assert record[col_name] is not None, f"'{col_name}' was None in {record}"


def _assert_seed_determinism(generator_cls, **extra_kwargs):
    """Two instances built with the same seed must produce identical output."""
    first = generator_cls(seed=42, **extra_kwargs).generate(5)
    second = generator_cls(seed=42, **extra_kwargs).generate(5)
    assert first == second


# ---------------------------------------------------------------------------
# Fixtures specific to this file (customer + generic/unknown tables)
# ---------------------------------------------------------------------------

@pytest.fixture
def customer_table():
    """Customer entity - routed through the same template as USER."""
    return Table(
        name="customers",
        columns=[
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("username", "varchar(50)", False),
            Column("email", "varchar(100)", False),
            Column("first_name", "varchar(50)", True),
            Column("last_name", "varchar(50)", True),
            Column("created_at", "timestamp", False),
        ],
        row_count=500,
        entity_type=EntityType.CUSTOMER,
    )


@pytest.fixture
def generic_table():
    """Table whose name matches no known entity pattern -> generic template.

    Exercises every branch of the type-based faker_mapping fallback
    (integer, boolean, text, timestamp) with no name-based special-casing.
    """
    return Table(
        name="widgets",
        columns=[
            Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
            Column("code", "varchar(20)", False),
            Column("quantity", "integer", False),
            Column("is_active", "boolean", False),
            Column("notes", "text", True),
            Column("created_at", "timestamp", False),
        ],
        row_count=200,
        entity_type=EntityType.UNKNOWN,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestGeneratedExecution:

    @pytest.fixture
    def factory(self):
        return GeneratorFactory()

    # -- user -----------------------------------------------------------

    def test_user_generator_executes(self, factory, user_table):
        schema = SchemaInfo("test", [user_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["users"]
        generator_cls = _load_generator_class(code)

        records = generator_cls().generate(5)
        _assert_valid_records(records, user_table, 5)

        _assert_seed_determinism(generator_cls)

    # -- customer (aliases the user template) ----------------------------

    def test_customer_generator_executes(self, factory, customer_table):
        schema = SchemaInfo("test", [customer_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["customers"]
        generator_cls = _load_generator_class(code)

        records = generator_cls().generate(5)
        _assert_valid_records(records, customer_table, 5)

        _assert_seed_determinism(generator_cls)

    # -- product ----------------------------------------------------------

    def test_product_generator_executes(self, factory, product_table):
        schema = SchemaInfo("test", [product_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["products"]
        generator_cls = _load_generator_class(code)

        records = generator_cls().generate(5)
        _assert_valid_records(records, product_table, 5)

        _assert_seed_determinism(generator_cls)

    # -- order (has non-nullable FK + type-mapped columns) -----------------

    def test_order_generator_executes(self, factory, order_table):
        schema = SchemaInfo("test", [order_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["orders"]
        generator_cls = _load_generator_class(code)

        records = generator_cls().generate(5)
        _assert_valid_records(records, order_table, 5)

        _assert_seed_determinism(generator_cls)

    # -- review (has FKs, rating, and a reference_data kwarg) ---------------

    def test_review_generator_executes(self, factory, review_table):
        schema = SchemaInfo("test", [review_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["reviews"]
        generator_cls = _load_generator_class(code)

        records = generator_cls().generate(5)
        _assert_valid_records(records, review_table, 5)
        for record in records:
            assert 1 <= record["rating"] <= 5

        _assert_seed_determinism(generator_cls)

    # -- generic / unknown entity type --------------------------------------

    def test_generic_generator_executes(self, factory, generic_table):
        schema = SchemaInfo("test", [generic_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["widgets"]
        generator_cls = _load_generator_class(code)

        records = generator_cls().generate(5)
        _assert_valid_records(records, generic_table, 5)

        _assert_seed_determinism(generator_cls)

    # -- fallback generator ---------------------------------------------

    def test_fallback_generator_executes(self, factory, user_table):
        code = factory._create_fallback_generator(user_table)
        generator_cls = _load_generator_class(code)

        records = generator_cls().generate(5)
        _assert_valid_records(records, user_table, 5)

        _assert_seed_determinism(generator_cls)
