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

from datetime import date, datetime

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


# ---------------------------------------------------------------------------
# Sequential primary keys (all templates)
# ---------------------------------------------------------------------------
#
# Every template used to hand integer primary-key columns off to either a
# random Faker call (product/order/review/generic, via the type-based
# faker_mapping) or an unconditional ``self.fake.uuid4()`` (user/customer,
# regardless of the column's actual declared type). Only the fallback
# generator produced a real sequence, and even that reset to 1 on every
# ``generate()`` call rather than continuing from an instance-level counter.
# A real auto-increment PK is contiguous across the whole table, so none of
# that reflects real schema behavior. These tests exec the generated code
# and check the actual id values, not just that the code compiles.

class TestSequentialPrimaryKeys:

    @pytest.fixture
    def factory(self):
        return GeneratorFactory()

    def _assert_sequential_ids(self, generator_cls, **extra_kwargs):
        records = generator_cls(**extra_kwargs).generate(5)
        assert [r["id"] for r in records] == [1, 2, 3, 4, 5]

    def test_user_template_sequential_pk(self, factory, user_table):
        schema = SchemaInfo("test", [user_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["users"]
        self._assert_sequential_ids(_load_generator_class(code))

    def test_customer_template_sequential_pk(self, factory, customer_table):
        schema = SchemaInfo("test", [customer_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["customers"]
        self._assert_sequential_ids(_load_generator_class(code))

    def test_product_template_sequential_pk(self, factory, product_table):
        schema = SchemaInfo("test", [product_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["products"]
        self._assert_sequential_ids(_load_generator_class(code))

    def test_order_template_sequential_pk(self, factory, order_table):
        schema = SchemaInfo("test", [order_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["orders"]
        self._assert_sequential_ids(_load_generator_class(code))

    def test_review_template_sequential_pk(self, factory, review_table):
        schema = SchemaInfo("test", [review_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["reviews"]
        self._assert_sequential_ids(_load_generator_class(code))

    def test_generic_template_sequential_pk(self, factory, generic_table):
        schema = SchemaInfo("test", [generic_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["widgets"]
        self._assert_sequential_ids(_load_generator_class(code))

    def test_fallback_template_sequential_pk(self, factory, order_table):
        code = factory._create_fallback_generator(order_table)
        self._assert_sequential_ids(_load_generator_class(code))

    def test_pk_counter_continues_across_generate_calls(self, factory, product_table):
        """A real auto-increment sequence doesn't reset - two calls to
        generate() on the same instance should continue the sequence rather
        than both starting at 1."""
        schema = SchemaInfo("test", [product_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["products"]
        generator = _load_generator_class(code)()

        first_batch = generator.generate(3)
        second_batch = generator.generate(2)

        assert [r["id"] for r in first_batch] == [1, 2, 3]
        assert [r["id"] for r in second_batch] == [4, 5]

    def test_uuid_primary_key_keeps_uuid_strategy(self, factory):
        """A non-integer (uuid) primary key must NOT be coerced into the
        sequential-integer strategy - it keeps generating uuids."""
        table = Table(
            name="accounts",
            columns=[
                Column("id", "uuid", False, constraints=[ConstraintType.PRIMARY_KEY]),
                Column("username", "varchar(50)", False),
                Column("email", "varchar(100)", False),
                Column("created_at", "timestamp", False),
            ],
            row_count=10,
            entity_type=EntityType.USER,
        )
        schema = SchemaInfo("test", [table], [], [])
        code = factory.create_generators_from_schema(schema).generators["accounts"]
        generator_cls = _load_generator_class(code)

        records = generator_cls(seed=42).generate(5)
        ids = [r["id"] for r in records]

        # Still string uuids, not the integer sequence, and still unique.
        assert all(isinstance(i, str) and len(i) == 36 for i in ids)
        assert len(set(ids)) == 5

    def test_seed_determinism_holds_with_sequential_pk(self, factory, order_table):
        """Adding the pk counter must not disturb seeded reproducibility:
        two freshly-seeded instances still produce identical records,
        sequential ids included."""
        schema = SchemaInfo("test", [order_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["orders"]
        generator_cls = _load_generator_class(code)

        _assert_seed_determinism(generator_cls)


# ---------------------------------------------------------------------------
# Name-based temporal detection
# ---------------------------------------------------------------------------
#
# A column NAME that reads as a timestamp (created_at, updated_at, *_at,
# *_date, date, timestamp, datetime) should generate a real date/datetime
# value even when the declared column type is a generic string (TEXT/
# VARCHAR) - which is exactly what SQLite uses for timestamp columns in
# practice. Before this, such columns fell through to the generic
# text/varchar Faker mapping and got lorem-ipsum prose instead of a date.
# Non-temporal names that merely happen to contain "date" as a substring
# (e.g. "update_flag") must NOT be misdetected.

class TestNameBasedTemporalDetection:

    @pytest.fixture
    def factory(self):
        return GeneratorFactory()

    @pytest.fixture
    def text_temporal_table(self):
        """TEXT-typed columns that should be detected as temporal by
        name, plus a deliberately similar-looking non-temporal name
        ('update_flag', which contains the substring "date") that must
        NOT be misdetected."""
        return Table(
            name="events",
            columns=[
                Column("id", "integer", False, constraints=[ConstraintType.PRIMARY_KEY]),
                Column("label", "TEXT", False),
                Column("created_at", "TEXT", False),
                Column("updated_at", "TEXT", True),
                Column("deleted_at", "TEXT", True),
                Column("event_date", "TEXT", True),
                Column("update_flag", "TEXT", False),
            ],
            row_count=50,
            entity_type=EntityType.UNKNOWN,
        )

    def _assert_parses_as_date_or_datetime(self, value, column_name):
        if isinstance(value, (datetime, date)):
            return
        assert isinstance(value, str), (
            f"{column_name} was neither a date object nor a string: {value!r}"
        )
        try:
            datetime.fromisoformat(value)
        except ValueError:
            pytest.fail(f"{column_name} value did not parse as a date/datetime: {value!r}")

    def test_generic_template_text_created_at_is_a_real_date(self, factory, text_temporal_table):
        schema = SchemaInfo("test", [text_temporal_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["events"]
        generator_cls = _load_generator_class(code)

        records = generator_cls(seed=7).generate(10)
        for record in records:
            for col_name in ("created_at", "updated_at", "deleted_at", "event_date"):
                if record.get(col_name) is not None:
                    self._assert_parses_as_date_or_datetime(record[col_name], col_name)

    def test_fallback_template_text_created_at_is_a_real_date(self, factory, text_temporal_table):
        code = factory._create_fallback_generator(text_temporal_table)
        generator_cls = _load_generator_class(code)

        records = generator_cls(seed=7).generate(10)
        for record in records:
            for col_name in ("created_at", "updated_at", "deleted_at", "event_date"):
                self._assert_parses_as_date_or_datetime(record[col_name], col_name)

    def test_similar_but_non_temporal_name_not_misdetected(self, factory, text_temporal_table):
        """'update_flag' contains the substring "date" (up-DATE) but is
        not a temporal column - it must keep generating text, not a
        parseable date."""
        schema = SchemaInfo("test", [text_temporal_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["events"]
        generator_cls = _load_generator_class(code)

        records = generator_cls(seed=7).generate(10)
        for record in records:
            assert isinstance(record["update_flag"], str)
            with pytest.raises(ValueError):
                datetime.fromisoformat(record["update_flag"])

    def test_temporal_detection_is_seed_deterministic(self, factory, text_temporal_table):
        schema = SchemaInfo("test", [text_temporal_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["events"]
        generator_cls = _load_generator_class(code)

        _assert_seed_determinism(generator_cls)

    def test_well_typed_timestamp_column_unaffected(self, factory, user_table):
        """A column already correctly typed as 'timestamp' (not a
        generic string) keeps using the type-based mapping - name
        detection only overrides the generic text/varchar/unrecognized
        cases, per user_table's 'created_at' column (type='timestamp')."""
        schema = SchemaInfo("test", [user_table], [], [])
        code = factory.create_generators_from_schema(schema).generators["users"]
        assert "self.fake.date_time()" in code
