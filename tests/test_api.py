"""Tests for the FastAPI application and endpoints."""

import pytest
from fastapi.testclient import TestClient

from test_data_workbench import __version__
from test_data_workbench.api.main import app


@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    with TestClient(app) as c:
        yield c


class TestDevelopmentRunner:

    def test_start_command_names_an_importable_app(self, monkeypatch):
        """`python -m test_data_workbench.api.main` hands Uvicorn a string to import."""
        import runpy
        import sys

        import uvicorn
        from uvicorn.importer import import_from_string

        targets = []
        monkeypatch.setattr(uvicorn, "run", lambda target, **kwargs: targets.append(target))
        monkeypatch.setattr(sys, "argv", ["main.py"])
        monkeypatch.delitem(sys.modules, "test_data_workbench.api.main")
        runpy.run_module("test_data_workbench.api.main", run_name="__main__")

        assert len(targets) == 1
        assert import_from_string(targets[0]).title == "Test Data Workbench API"


class TestRootEndpoint:

    def test_root_returns_200(self, client):
        response = client.get("/")
        assert response.status_code == 200

    def test_root_has_version(self, client):
        data = client.get("/").json()
        assert data["version"] == __version__

    def test_root_has_status(self, client):
        data = client.get("/").json()
        assert data["status"] == "operational"

    def test_root_has_capabilities(self, client):
        data = client.get("/").json()
        assert "capabilities" in data
        assert len(data["capabilities"]) > 0

    def test_root_has_endpoints_list(self, client):
        data = client.get("/").json()
        assert "endpoints" in data


class TestHealthEndpoint:

    def test_health_returns_200(self, client):
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_status_healthy(self, client):
        data = client.get("/health").json()
        assert data["status"] == "healthy"

    def test_health_has_version(self, client):
        data = client.get("/health").json()
        assert data["version"] == __version__

    def test_health_has_features(self, client):
        data = client.get("/health").json()
        assert "features_enabled" in data

    def test_health_has_system_info(self, client):
        data = client.get("/health").json()
        assert "system_info" in data


class TestSchemaEndpoints:

    def test_analyze_returns_response(self, client):
        response = client.post("/v4/schema/analyze", json={
            "connection": {
                "connection_string": "demo://test",
                "timeout": 10,
            },
            "rapid_mode": True,
        })
        assert response.status_code == 200
        data = response.json()
        assert "success" in data

    def test_analyze_invalid_connection_returns_fallback(self, client):
        response = client.post("/v4/schema/analyze", json={
            "connection": {
                "connection_string": "invalid://bad",
            },
        })
        assert response.status_code == 200
        data = response.json()
        # Should return a fallback response, not a 500
        assert "success" in data

    def test_schema_status(self, client):
        response = client.get("/v4/schema/status")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "operational"

    def test_clear_cache(self, client):
        response = client.delete("/v4/schema/analyze/cache")
        assert response.status_code == 200
        data = response.json()
        assert data["cache_now_empty"] is True

    def test_get_cached_not_found(self, client):
        response = client.get("/v4/schema/analyze/nonexistent_db")
        assert response.status_code == 404


class TestGeneratorEndpoints:

    def test_create_generators(self, client):
        response = client.post("/v4/generators/create", json={
            "database_name": "test_db",
            "entity_types": ["user", "product"],
            "skill_level": "beginner",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["generators_created"] == 2

    def test_generate_data(self, client):
        response = client.post("/v4/generators/generate", json={
            "scenario": "testing",
            "entities": {"users": 10},
        })
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True


class TestTemplateEndpoints:

    def test_list_templates(self, client):
        response = client.get("/v4/templates/list")
        assert response.status_code == 200
        data = response.json()
        assert "templates" in data
        assert len(data["templates"]) > 0


class TestValidationEndpoints:

    def test_validate_contribution(self, client):
        response = client.post("/v4/validation/validate-contribution", json={
            "file_path": "test.py",
            "content": "class Foo: pass",
            "contribution_type": "generator",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True


class TestDeploymentEndpoints:

    def test_rapid_deployment(self, client):
        response = client.post("/v4/deployment/rapid", json={
            "connection": {
                "connection_string": "demo://test",
                "timeout": 30,
            },
            "output_preference": "minimal",
            "target_time": 90,
        })
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "completion_time" in data

    def test_deployment_status(self, client):
        response = client.get("/v4/deployment/rapid/status")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "operational"

    def test_deployment_not_found(self, client):
        response = client.get("/v4/deployment/rapid/nonexistent_id")
        assert response.status_code == 404

    def test_benchmark(self, client):
        response = client.post("/v4/deployment/rapid/benchmark")
        assert response.status_code == 200
        data = response.json()
        assert "benchmark_completed" in data


class TestTeamEndpoints:

    def test_team_status(self, client):
        response = client.get("/v4/team/status")
        assert response.status_code == 200
        data = response.json()
        assert "system_health" in data

    def test_team_dashboard(self, client):
        response = client.get("/v4/team/dashboard")
        assert response.status_code == 200
        data = response.json()
        assert data["team_status"] == "active"


class TestErrorHandling:

    def test_404_custom_handler(self, client):
        response = client.get("/nonexistent/path")
        assert response.status_code == 404
        data = response.json()
        assert "available_endpoints" in data

    def test_process_time_header(self, client):
        response = client.get("/")
        assert "x-process-time" in response.headers
