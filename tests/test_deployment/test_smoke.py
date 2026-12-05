"""Smoke tests (V1.32 #154) — the checks CI runs after a deployment.

These run against the real app through TestClient (no server needed)
and mirror scripts/smoke_test.py, which runs the same checks against
a live URL. Keys are read from the environment at request time, so
each test controls them with monkeypatch.
"""

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.auth import API_KEY_ENV_VAR, READONLY_API_KEY_ENV_VAR

client = TestClient(app)

FULL_KEY = "test-full-key-154"
READONLY_KEY = "test-readonly-key-154"


@pytest.fixture(autouse=True)
def _clean_api_key_env(monkeypatch):
    monkeypatch.delenv(API_KEY_ENV_VAR, raising=False)
    monkeypatch.delenv(READONLY_API_KEY_ENV_VAR, raising=False)


@pytest.fixture(autouse=True)
def _real_app_dependencies():
    """Smoke tests must exercise the real app, not a mocked one.

    Other test modules install ``dependency_overrides`` on the shared
    ``app`` object at import time and never clear them — e.g.
    ``tests/test_api/test_api_integration.py`` overrides
    ``verify_api_key`` at module level, so every later request in the
    same pytest session passes authentication. Without clearing the
    overrides here, these smoke tests would report 200 for requests
    that the real app rejects with 401/403/503. Clearing is scoped
    to this file on purpose: the leaking modules rely on their
    overrides, so a global cleanup would break them. Fixing the leak
    at the source (per-test fixtures instead of module-level
    overrides) is a separate cleanup, not part of #154.
    """
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_smoke_health_is_public():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_smoke_execute_without_configured_key_returns_503():
    response = client.post("/api/v1/ask", json={"query": "smoke test"})
    assert response.status_code == 503


def test_smoke_execute_without_header_returns_401(monkeypatch):
    monkeypatch.setenv(API_KEY_ENV_VAR, FULL_KEY)
    response = client.post("/api/v1/ask", json={"query": "smoke test"})
    assert response.status_code == 401


def test_smoke_execute_with_readonly_key_returns_403(monkeypatch):
    monkeypatch.setenv(API_KEY_ENV_VAR, FULL_KEY)
    monkeypatch.setenv(READONLY_API_KEY_ENV_VAR, READONLY_KEY)
    response = client.post(
        "/api/v1/ask",
        json={"query": "smoke test"},
        headers={"X-API-Key": READONLY_KEY},
    )
    assert response.status_code == 403


def test_smoke_authenticated_read_of_unknown_execution_returns_404(
    monkeypatch,
):
    monkeypatch.setenv(API_KEY_ENV_VAR, FULL_KEY)
    response = client.get(
        "/api/v1/executions/smoke-test-unknown-id",
        headers={"X-API-Key": FULL_KEY},
    )
    assert response.status_code == 404
