"""The API contract: the schema is valid OpenAPI, it documents the API key and the error statuses the code raises,
and the interactive docs are not served in production."""
import pytest

from tests.test_service import Harness


def test_schema_is_valid_openapi_and_documents_auth_and_errors(tmp_path):
    validator = pytest.importorskip("openapi_spec_validator")
    spec = Harness(tmp_path, key="k").app.openapi()
    validator.validate(spec)
    assert spec["components"]["securitySchemes"]["APIKeyHeader"]["name"] == "X-API-Key"
    ops = spec["paths"]
    assert {"401", "429"} <= set(ops["/runs"]["post"]["responses"]) and "413" in ops["/runs"]["post"]["responses"]
    assert {"404", "409"} <= set(ops["/runs/{run_id}/confirm"]["post"]["responses"])
    assert {"/runs", "/runs/{run_id}", "/runs/{run_id}/report", "/runs/{run_id}/confirm", "/stats", "/health", "/webhooks/github"} <= set(ops)


def test_interactive_docs_are_served_in_development_only(tmp_path):
    dev = Harness(tmp_path, key="k")
    assert dev.http.get("/openapi.json").status_code == 200 and dev.http.get("/docs").status_code == 200
    (tmp_path / "p").mkdir()
    prod = Harness(tmp_path / "p", key="k" * 32, environment="production", github_webhook_secret="s" * 32,
                   github_allowed_repos="o/r", auto_create_tables=False)
    assert all(prod.http.get(p).status_code == 404 for p in ("/openapi.json", "/docs", "/redoc"))
