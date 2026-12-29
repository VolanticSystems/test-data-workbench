"""The API endpoints that create generators, produce rows and check code.

Every test here uses a real database, so that an endpoint returning canned
results would fail.
"""

import csv
import io
import sqlite3

import pytest
from fastapi.testclient import TestClient

from test_data_workbench.api.analyses import AnalysisStore, StoredAnalysis, analyses
from test_data_workbench.api.main import app
from test_data_workbench.cli.demo import build_demo_database, connection_string_for
from test_data_workbench.core.models import SchemaInfo


@pytest.fixture
def client():
    analyses.clear()
    with TestClient(app) as c:
        yield c
    analyses.clear()


@pytest.fixture
def demo_path(tmp_path):
    path = tmp_path / "shop.db"
    build_demo_database(path)
    return path


@pytest.fixture
def analyzed(client, demo_path):
    response = client.post("/v4/schema/analyze", json={
        "connection": {"connection_string": connection_string_for(demo_path)},
    })
    assert response.json()["success"] is True
    assert response.json()["database_name"] == "shop.db"
    return client


class TestAnalyze:

    def test_unreachable_database_is_not_a_success(self, client, tmp_path):
        missing = tmp_path / "no_such_directory" / "x.db"
        data = client.post("/v4/schema/analyze", json={
            "connection": {"connection_string": f"sqlite:///{missing.as_posix()}"},
        }).json()
        assert data["success"] is False
        assert data["analysis_metadata"]["error"]
        assert client.get("/v4/schema/status").json()["cache_info"]["cached_analyses"] == 0

    def test_analysis_can_be_fetched_by_name(self, analyzed):
        data = analyzed.get("/v4/schema/analyze/shop.db").json()
        assert data["tables_found"] == 5
        assert data["analysis_time"] > 0


class TestCreate:

    def create(self, client, **overrides):
        body = {"database_name": "shop.db", "entity_types": []}
        return client.post("/v4/generators/create", json={**body, **overrides})

    def test_returns_code_that_runs(self, analyzed):
        data = self.create(analyzed).json()
        assert data["generators_created"] == 5
        assert data["templates_created"] == 5
        for path, code in data["files"].items():
            compile(code, path, "exec")
        namespace = {}
        exec(data["files"]["generators/users.py"], namespace)
        assert len(namespace["UsersGenerator"](seed=1).generate(3)) == 3

    def test_filters_by_entity_type_or_table(self, analyzed):
        files = self.create(analyzed, entity_types=["user", "categories"], skill_level="advanced").json()["files"]
        assert set(files) == {
            "generators/users.py", "generators/templates/users_advanced.py",
            "generators/categories.py", "generators/templates/categories_advanced.py",
        }

    def test_without_relationships_still_compiles(self, analyzed):
        files = self.create(analyzed, include_relationships=False).json()["files"]
        for path, code in files.items():
            compile(code, path, "exec")

    def test_unknown_type_and_unknown_database_are_refused(self, analyzed):
        assert self.create(analyzed, entity_types=["spaceship"]).status_code == 422
        missing = self.create(analyzed, database_name="other")
        assert missing.status_code == 404
        assert "/v4/schema/analyze" in str(missing.json())


class TestGenerate:

    def generate(self, client, **body):
        return client.post("/v4/generators/generate", json=body)

    def test_rows_match_the_request_and_refer_to_each_other(self, analyzed):
        data = self.generate(analyzed, entities={"order_items": 15}).json()
        assert data["success"] is True, data["errors"]
        assert data["records_generated"]["order_items"] == 15
        rows = data["data"]
        orders = {r["id"] for r in rows["orders"]}
        products = {r["id"] for r in rows["products"]}
        assert all(r["order_id"] in orders and r["product_id"] in products for r in rows["order_items"])
        assert all(data["validation_results"].values())

    def test_scenario_sets_the_counts(self, analyzed):
        data = self.generate(analyzed, scenario="testing").json()
        assert data["records_generated"]["products"] == 25
        assert data["records_generated"]["orders"] == 30

    def test_csv(self, analyzed):
        text = self.generate(analyzed, entities={"users": 4}, format="csv").json()["data"]["users"]
        rows = list(csv.DictReader(io.StringIO(text)))
        assert len(rows) == 4
        assert all("@" in row["email"] for row in rows)

    def test_sql_loads_into_the_analyzed_database(self, analyzed, demo_path):
        data = self.generate(analyzed, entities={"order_items": 20, "users": 5}, format="sql").json()
        with sqlite3.connect(demo_path) as conn:
            conn.execute("PRAGMA foreign_keys = OFF")
            for table in data["data"]:
                conn.execute(f'DELETE FROM "{table}"')
            conn.commit()
            conn.execute("PRAGMA foreign_keys = ON")
            for statements in data["data"].values():
                conn.executescript(statements)
            assert conn.execute("SELECT COUNT(*) FROM order_items").fetchone()[0] == 20
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.close()

    def test_validation_can_be_turned_off(self, analyzed):
        assert self.generate(analyzed, entities={"users": 1}, validate=False).json()["validation_results"] == {}

    @pytest.mark.parametrize("body", [
        {"entities": {"spaceships": 5}},
        {"entities": {"users": -1}},
        {"entities": {"users": 1_000_000}},
        {"scenario": "no_such_scenario"},
        {"format": "xml"},
    ])
    def test_bad_requests_are_refused(self, analyzed, body):
        assert self.generate(analyzed, **body).status_code == 422

    def test_needs_an_analysis_first(self, client):
        assert self.generate(client, entities={"users": 1}).status_code == 404

    def test_a_generator_that_fails_is_reported(self, analyzed, monkeypatch):
        from test_data_workbench.adaptation.generator_factory import GeneratorFactory

        monkeypatch.setattr(GeneratorFactory, "_create_user_generator", lambda *a: "raise RuntimeError('broken')")
        # The specialization table is built per instance, so the patch takes effect there.
        data = self.generate(analyzed, entities={"users": 3}).json()
        assert data["success"] is False
        assert "users" in data["errors"][0]


class TestValidate:

    def validate(self, client, content, kind="generator", path="mine.py"):
        return client.post("/v4/validation/validate-contribution", json={
            "file_path": path, "content": content, "contribution_type": kind,
        }).json()

    def test_accepts_a_generated_generator(self, analyzed):
        code = analyzed.post("/v4/generators/create", json={
            "database_name": "shop.db", "entity_types": ["user"],
        }).json()["files"]["generators/users.py"]
        assert self.validate(analyzed, code)["valid"] is True

    @pytest.mark.parametrize("content, reason", [
        ("class Foo: pass", "No generator classes"),
        ("class MyGenerator(", "Syntax error"),
        ("import subprocess\nclass MyGenerator:\n    def __init__(self): pass\n    def generate(self, n): return []",
         "Dangerous import"),
    ])
    def test_rejects_bad_code(self, client, content, reason):
        data = self.validate(client, content)
        assert data["valid"] is False
        assert reason in " ".join(data["errors"])

    def test_scenarios(self, client):
        assert self.validate(client, "name: x\nentities:\n  users: 5\n", "scenario", "x.yaml")["valid"] is True
        assert self.validate(client, "name: x\nentities:\n  users: -5\n", "scenario", "x.yaml")["valid"] is False
        assert self.validate(client, "a: [1", "scenario", "x.yaml")["valid"] is False


class TestTemplates:

    def test_templates_are_working_code(self, client):
        data = client.get("/v4/templates/list").json()
        assert len(data["templates"]) == 15
        for template in data["templates"]:
            compile(template["template_code"], template["name"], "exec")
            assert "def generate" in template["template_code"]
        assert "tdw validate" in data["contribution_guide"]

    def test_filters(self, client):
        data = client.get("/v4/templates/list", params={"entity_type": "order", "skill_level": "advanced"}).json()
        assert [(t["entity_type"], t["skill_level"]) for t in data["templates"]] == [("order", "advanced")]


class TestAnalysisStore:

    def test_keeps_the_most_recently_used(self):
        store = AnalysisStore(limit=2)
        for name in ("a", "b"):
            store.add(name, StoredAnalysis(SchemaInfo(name, [], [], []), None))
        store.get("a")
        store.add("c", StoredAnalysis(SchemaInfo("c", [], [], []), None))
        assert store.names() == ["a", "c"]
        assert store.find().schema.database_name == "c"
        assert store.find("b") is None


def test_no_team_endpoints_remain(client):
    assert not [path for path in client.get("/openapi.json").json()["paths"] if "/team" in path]
