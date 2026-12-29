"""Tests for generated source: structure, order, values and repeatability."""

import subprocess
import sys

import pytest

from test_data_workbench.adaptation.config_builder import ConfigurationBuilder
from test_data_workbench.adaptation.constraint_check import check_constraints, run_generators
from test_data_workbench.adaptation.generator_factory import GeneratorFactory
from test_data_workbench.core.identifiers import markdown_code, module_name, module_names
from test_data_workbench.core.models import Column, ConstraintType, EntityType, ForeignKey, Relationship, SchemaInfo, Table
from test_data_workbench.core.template_generator import TeamTemplateGenerator
from test_data_workbench.core.values import kind_of, value_expression

PK = [ConstraintType.PRIMARY_KEY]


def load(code):
    namespace = {"__name__": "generated"}
    exec(code, namespace)
    return next(v for n, v in namespace.items() if isinstance(v, type) and n.endswith("Generator"))


def generator_for(table, **kwargs):
    code = GeneratorFactory().create_generators_from_schema(SchemaInfo("d", [table], [], [])).generators[table.name]
    return load(code)(**kwargs)


class TestStructure:

    def test_every_table_gets_code_that_compiles(self, demo_schema):
        result = GeneratorFactory().create_generators_from_schema(demo_schema)
        for table in demo_schema.tables:
            compile(result.generators[table.name], "x.py", "exec")
            compile(result.fallback_generators[table.name], "x.py", "exec")
        assert "users" in result.dependencies["orders"]
        assert result.modules["orders"] == "orders"

    def test_fallback_keeps_the_columns_and_types(self, user_table):
        rows = load(GeneratorFactory._create_simple_fallback(user_table))(seed=1).generate(3)
        assert list(rows[0]) == [c.name for c in user_table.columns]
        assert [r["id"] for r in rows] == [1, 2, 3]

    def test_empty_schema(self, empty_schema):
        assert GeneratorFactory().create_generators_from_schema(empty_schema).generators == {}

    def test_runs_as_a_script(self, tmp_path, order_table):
        path = tmp_path / "orders.py"
        path.write_text(GeneratorFactory().create_generators_from_schema(
            SchemaInfo("d", [order_table], [], [])).generators["orders"], encoding="utf-8")
        result = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        assert len(result.stdout.splitlines()) == 5


class TestOrder:

    def sort(self, names, pairs):
        tables = [Table(n, [Column("id", "integer")]) for n in names]
        relationships = [Relationship(a, b, "x", "id", "many_to_one") for a, b in pairs]
        return [t.name for t in GeneratorFactory.sort_by_dependencies(tables, relationships)]

    def test_parents_first(self):
        assert self.sort(["c", "b", "a"], [("c", "b"), ("b", "a"), ("c", "a")]) == ["a", "b", "c"]

    def test_cycles_and_unknown_tables_end(self):
        assert sorted(self.sort(["a", "b"], [("a", "b"), ("b", "a"), ("a", "a"), ("a", "elsewhere")])) == ["a", "b"]

    def test_a_cycle_is_broken_where_null_is_allowed(self):
        tables = [Table(n, [Column("id", "integer")]) for n in ("downstream", "a", "b", "c")]
        relationships = [
            Relationship("downstream", "a", "x", "id", "many_to_one", required=False),
            Relationship("a", "b", "x", "id", "many_to_one"),
            Relationship("b", "c", "x", "id", "many_to_one", required=False),
            Relationship("c", "a", "x", "id", "many_to_one"),
        ]
        assert [t.name for t in GeneratorFactory.sort_by_dependencies(tables, relationships)] == \
            ["b", "a", "downstream", "c"]

    def test_long_chains(self):
        names = [f"t{i}" for i in range(3000)]
        assert self.sort(names, list(zip(names, names[1:]))) == names[::-1]


class TestIdentifiers:

    @pytest.mark.parametrize("name, expected", [
        ("users", "users"), ("OrderItems", "order_items"), ("Line Items", "line_items"), ("2fa", "t_2fa"),
        ("class", "class_"), ("con", "con_"), ("calendar", "calendar_"), ("../../x", "x"), ("日本", "table"), ("", "table"),
        ("café", "cafe"), ("a" * 300, "a" * 80),
    ])
    def test_module_name(self, name, expected):
        assert module_name(name) == expected

    def test_names_stay_distinct(self):
        names = ["Users", "users", "USERS", "日本", "日本語", "a-b", "a_b", "users_2"]
        modules = module_names(names)
        assert len({m.lower() for m in modules.values()}) == len(names)
        assert all(m.isidentifier() and m.isascii() for m in modules.values())

    def test_markdown_code(self):
        assert markdown_code("a`b") == "`` a`b ``"
        assert "\n" not in markdown_code("a\nb")


class TestValues:

    @pytest.mark.parametrize("declared, kind", [
        ("INTEGER", "integer"), ("SMALLINT", "integer"), ("BIGINT", "integer"), ("int4", "integer"),
        ("VARCHAR(50)", "string"), ("TEXT", "string"), ("NUMERIC(10, 2)", "numeric"), ("REAL", "float"),
        ("DOUBLE PRECISION", "float"), ("BOOLEAN", "boolean"), ("TIMESTAMP", "datetime"), ("DATETIME", "datetime"),
        ("DATE", "date"), ("TIME", "time"), ("INTERVAL", "interval"), ("POINT", "point"), ("BLOB", "binary"),
        ("INT4RANGE", "number_range"), ("CUSTOMTYPE", "unknown"),
    ])
    def test_kind_from_declaration(self, declared, kind):
        assert kind_of(Column("x", declared)) == kind

    @pytest.mark.parametrize("name, declared, expected", [
        ("email", "varchar(100)", "email()"), ("phone_number", "varchar(20)", "numerify"),
        ("full_name", "varchar(100)", "fake.name()"), ("street_address", "text", "street_address()"),
        ("country", "char(2)", "country_code()"), ("rating", "smallint", "randint(1, 5)"),
        ("birth_date", "date", "1950, 2005"), ("capacity", "integer", "randint"),
        ("email_verified", "boolean", "random() < 0.5"), ("total_items", "integer", "randint"),
        ("updated", "text", "text("), ("created_at", "text", "_datetime()"),
    ])
    def test_expression(self, name, declared, expected):
        assert expected in value_expression(Column(name, declared))

    def test_unknown_types_are_reported(self):
        table = Table("t", [Column("id", "integer", constraints=PK), Column("g", "GEOMETRY", nullable=False)])
        result = GeneratorFactory().create_generators_from_schema(SchemaInfo("d", [table], [], []))
        assert "g" in result.warnings[0]


class TestReferences:

    def test_plain_values_and_rows_both_work(self):
        table = Table("orders", [Column("id", "integer", constraints=PK), Column("user_id", "integer", nullable=False)],
                      foreign_key_sets=[ForeignKey(["user_id"], "users", ["id"])])
        for parents in ([7, 8], [{"id": 7}, {"id": 8}]):
            rows = generator_for(table, reference_data={"users": parents}).generate(20)
            assert {r["user_id"] for r in rows} == {7, 8}

    def test_running_out_of_parents_is_explained(self):
        table = Table("profiles", [Column("user_id", "integer", constraints=PK, nullable=False)],
                      foreign_key_sets=[ForeignKey(["user_id"], "users", ["id"])])
        with pytest.warns(UserWarning, match="one row of users per row"):
            assert len(generator_for(table, reference_data={"users": [1, 2]}).generate(3)) == 2

    def test_later_batches_continue(self):
        table = Table("t", [Column("id", "integer", constraints=PK), Column("code", "char(1)", nullable=False)],
                      unique_sets=[["code"]])
        generator = generator_for(table, seed=1)
        rows = generator.generate(5) + generator.generate(5)
        assert [r["id"] for r in rows] == list(range(1, 11))
        assert len({r["code"] for r in rows}) == 10


class TestRepeatability:

    def test_same_seed_same_rows_on_any_day(self, demo_schema, monkeypatch):
        code = GeneratorFactory().create_generators_from_schema(demo_schema).generators
        counts = {t.name: 50 for t in demo_schema.tables}
        first, _, _ = run_generators(demo_schema, code, counts, seed=5)
        import time
        now = time.time()
        monkeypatch.setattr(time, "time", lambda: now + 400 * 86400)
        assert run_generators(demo_schema, code, counts, seed=5)[0] == first
        assert run_generators(demo_schema, code, counts, seed=6)[0] != first
        assert check_constraints(demo_schema, first).all_passed

    def test_known_values(self):
        """Fixed expectations, so that a difference between systems or Python versions shows up in CI."""
        table = Table("t", [Column("id", "integer", constraints=PK), Column("n", "integer", nullable=False),
                            Column("price", "numeric(6,2)", nullable=False), Column("at", "timestamp", nullable=False)])
        row = generator_for(table, seed=42).generate(1)[0]
        assert (row["n"], row["price"], row["at"].isoformat()) == KNOWN


KNOWN = (655, 111.33, "2022-05-04T11:40:21")


class TestSupportingFiles:

    def test_one_to_one_tables_do_not_outnumber_their_parents(self):
        users = Table("users", [Column("id", "integer", constraints=PK, nullable=False)])
        things = Table("things", [Column("user_id", "integer", constraints=PK, nullable=False)],
                       foreign_key_sets=[ForeignKey(["user_id"], "users", ["id"])])
        flags = Table("flags", [Column("flag", "boolean", constraints=PK, nullable=False)])
        users.entity_type = EntityType.USER
        things.entity_type = EntityType.ORDER
        for scenario in ConfigurationBuilder().create_scenario_templates(
                SchemaInfo("d", [things, users, flags], [], [])).values():
            assert scenario.entities["things"] <= scenario.entities["users"]
            assert scenario.entities["flags"] <= 2

    def test_every_table_is_in_every_scenario(self, demo_schema):
        demo_schema.tables.append(Table("mystery", [Column("id", "integer")]))
        for scenario in ConfigurationBuilder().create_scenario_templates(demo_schema).values():
            assert set(scenario.entities) == {t.name for t in demo_schema.tables}

    @pytest.mark.parametrize("level", ["beginner", "intermediate", "advanced"])
    def test_starting_templates_run(self, level, user_table):
        for table in (None, user_table):
            rows = load(TeamTemplateGenerator().create_generator_template("user", table, level))(seed=1).generate(2500)
            assert len(rows) == 2500
            assert rows[2]["id"] == 3

    def test_readme_describes_structure_not_data(self, demo_schema):
        demo_schema.tables[0].row_count = 987654
        readme = TeamTemplateGenerator().create_readme_template(demo_schema)
        assert "987654" not in readme
        assert "`orders`" in readme
