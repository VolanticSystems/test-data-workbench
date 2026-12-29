"""Nothing may report success for work it did not do."""

import json
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from test_data_workbench.adaptation.generator_factory import GeneratorFactory
from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer
from test_data_workbench.api.main import app
from test_data_workbench.cli.demo import build_demo_database, connection_string_for
from test_data_workbench.cli.main import main
from test_data_workbench.core.naming import name_expression


@pytest.fixture
def demo_conn(tmp_path):
    path = tmp_path / "shop.db"
    build_demo_database(path)
    return connection_string_for(path)


@pytest.fixture
def broken_connections(tmp_path):
    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).close()
    empty.touch()
    return {
        "missing file": connection_string_for(tmp_path / "typo.db"),
        "no tables": connection_string_for(empty),
        "no server": "postgresql://user:hunter2@127.0.0.1:1/nothing",
        "not a url": "nonsense",
    }


@pytest.mark.parametrize("kind", ["missing file", "no tables", "no server", "not a url"])
class TestUnusableDatabase:

    def test_deploy_fails_and_writes_nothing(self, broken_connections, kind, tmp_path, capsys):
        out = tmp_path / "out"
        assert main(["deploy", broken_connections[kind], "--output", str(out)]) == 1
        printed = capsys.readouterr().out
        assert "Deployment complete" not in printed
        assert "checks passed" not in printed
        assert "hunter2" not in printed
        assert not out.exists()

    @pytest.mark.parametrize("output_format", ["table", "json", "summary"])
    def test_analyze_fails(self, broken_connections, kind, output_format, capsys):
        assert main(["analyze", broken_connections[kind], "--format", output_format]) == 1
        printed = capsys.readouterr().out
        assert "Analysis failed" in printed
        assert "error_fallback" not in printed

    def test_api_reports_failure(self, broken_connections, kind, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        body = {"connection": {"connection_string": broken_connections[kind]}}
        with TestClient(app, base_url="http://localhost") as client:
            deployed = client.post("/v4/deployment/rapid", json=body).json()
            assert deployed["success"] is False
            assert deployed["target_achieved"] is False
            assert deployed["errors"]
            assert not any(deployed["outputs_created"].values())
            assert client.post("/v4/schema/analyze", json=body).json()["success"] is False
        assert not (tmp_path / "generated").exists()


def test_mistyped_sqlite_path_does_not_create_a_file(tmp_path):
    main(["analyze", connection_string_for(tmp_path / "typo.db")])
    assert not (tmp_path / "typo.db").exists()


class TestDeployment:

    def test_api_deploy_works_in_a_new_directory(self, demo_conn, tmp_path, monkeypatch):
        work = tmp_path / "work"
        work.mkdir()
        monkeypatch.chdir(work)
        with TestClient(app, base_url="http://localhost") as client:
            data = client.post("/v4/deployment/rapid", json={
                "connection": {"connection_string": demo_conn},
            }).json()
        assert data["success"] is True, data["errors"]
        assert data["outputs_created"]["generators"] == 5
        assert (work / data["output_directory"] / "generators" / "users.py").is_file()

    def test_benchmark_measures_a_real_run(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        with TestClient(app, base_url="http://localhost") as client:
            data = client.post("/v4/deployment/rapid/benchmark").json()
        assert data["benchmark_completed"] is True
        assert data["outputs_generated"]["generators"] == 5
        assert list(tmp_path.iterdir()) == []

    def test_files_that_cannot_be_written_fail_the_deploy(self, demo_conn, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        (out / "generators").write_text("a file where the directory should go")
        assert main(["deploy", demo_conn, "--output", str(out)]) == 1

    def test_every_table_is_used(self, tmp_path):
        path = tmp_path / "many.db"
        with sqlite3.connect(path) as conn:
            for i in range(35):
                conn.execute(f"CREATE TABLE t{i} (id INTEGER PRIMARY KEY, label TEXT)")
        conn.close()
        out = tmp_path / "out"
        assert main(["deploy", connection_string_for(path), "--output", str(out)]) == 0
        assert len(list((out / "generators").glob("*.py"))) == 35
        readme = (out / "README.md").read_text(encoding="utf-8")
        assert len(re.findall(r"^\| `t\d+` ", readme, re.MULTILINE)) == 35

    def test_tables_that_cannot_be_read_are_named(self, demo_conn, tmp_path, monkeypatch, capsys):
        original = SchemaAnalyzer._analyze_table

        async def fail_on_orders(self, engine, inspector, table_name, *rest):
            return None if table_name == "orders" else await original(self, engine, inspector, table_name, *rest)

        monkeypatch.setattr(SchemaAnalyzer, "_analyze_table", fail_on_orders)
        main(["deploy", demo_conn, "--output", str(tmp_path / "out")])
        assert "could not be read: orders" in " ".join(capsys.readouterr().out.split())


class TestNames:

    @pytest.mark.parametrize("column, table, expected", [
        ("first_name", "users", "first_name()"),
        ("FirstName", "users", "first_name()"),
        ("last_name", "users", "last_name()"),
        ("surname", "people", "last_name()"),
        ("username", "users", "user_name()"),
        ("full_name", "users", "fake.name()"),
        ("name", "employees", "fake.name()"),
        ("author_name", "books", "fake.name()"),
        ("name", "categories", "words(2)"),
        ("product_name", "orders", "words(2)"),
        ("company_name", "users", "company()"),
        ("filename", "uploads", "file_name()"),
        ("stage_name", "artists", "fake.name()"),
        ("lname", "users", "last_name()"),
    ])
    def test_expression(self, column, table, expected):
        assert expected in name_expression(column, table)

    def test_generated_people_have_plausible_names(self, demo_conn):
        import asyncio

        schema = asyncio.run(SchemaAnalyzer().analyze_production_schema(demo_conn))
        namespace = {}
        exec(GeneratorFactory().create_generators_from_schema(schema).generators["users"], namespace)
        rows = namespace["UsersGenerator"](seed=3).generate(3000)
        assert not [r for r in rows if " " in r["first_name"] or " " in r["username"]]
        assert len({r["username"] for r in rows}) == 3000
        json.dumps(rows, default=str)
