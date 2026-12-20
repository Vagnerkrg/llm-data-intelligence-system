"""Tests for the canonical error envelope on the real app (V1.30 #173).

The handlers registered in ``src/api/app.py`` must turn every error from
the real app into the canonical ``{"error": {...}}`` body. These tests
exercise the real app (not a bare test app), with the real API key check:
the ``real_auth`` fixture removes the ``verify_api_key`` dependency
override that ``test_api_integration.py`` sets at import time, and
restores it afterwards so the other integration tests keep working.
"""

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.auth import (
    API_KEY_ENV_VAR,
    verify_api_key,
    verify_api_key_or_session,
)
from src.api.dependencies import get_execution_trace_service
from src.core.exceptions import ApplicationException


TEST_API_KEY = "test-api-key-173"


client = TestClient(
    app,
)


@pytest.fixture
def real_auth(
    monkeypatch: pytest.MonkeyPatch,
):
    """Use the real API key check with a test key for one test."""
    monkeypatch.setenv(
        API_KEY_ENV_VAR,
        TEST_API_KEY,
    )

    # Gaps #346: /api/v1/ask aceita chave ou sessao; remover os
    # overrides das duas identidades para testar a cadeia real.
    saved_overrides = {
        dep: app.dependency_overrides.pop(dep, None)
        for dep in (verify_api_key, verify_api_key_or_session)
    }

    yield

    for dep, saved_override in saved_overrides.items():
        if saved_override is not None:
            app.dependency_overrides[dep] = saved_override
        else:
            app.dependency_overrides.pop(dep, None)


def _assert_canonical_error(
    response,
    *,
    status_code: int,
    code: str,
    category: str,
) -> dict:
    """Assert the canonical error envelope and return the error object."""
    assert response.status_code == status_code

    payload = response.json()

    assert "detail" not in payload

    error = payload["error"]

    assert error["code"] == code
    assert error["category"] == category
    assert isinstance(error["message"], str)
    assert error["message"]

    return error


def test_missing_key_returns_canonical_401(
    real_auth: None,
) -> None:
    """A request without an API key must return the canonical 401."""
    response = client.post(
        "/api/v1/ask",
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )

    _assert_canonical_error(
        response,
        status_code=401,
        code="AUTHENTICATION_REQUIRED",
        category="authentication",
    )

    assert TEST_API_KEY not in response.text


def test_invalid_key_returns_canonical_403(
    real_auth: None,
) -> None:
    """A request with a wrong API key must return the canonical 403."""
    response = client.post(
        "/api/v1/ask",
        headers={
            "X-API-Key": "wrong-key",
        },
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )

    _assert_canonical_error(
        response,
        status_code=403,
        code="FORBIDDEN",
        category="authorization",
    )

    assert "wrong-key" not in response.text


def test_unconfigured_key_returns_canonical_503(
    real_auth: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a configured key the API must fail closed with a canonical 503."""
    monkeypatch.delenv(
        API_KEY_ENV_VAR,
        raising=False,
    )

    response = client.post(
        "/api/v1/ask",
        headers={
            "X-API-Key": TEST_API_KEY,
        },
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )

    _assert_canonical_error(
        response,
        status_code=503,
        code="SERVICE_UNAVAILABLE",
        category="infrastructure",
    )


def test_unknown_execution_returns_canonical_404(
    real_auth: None,
) -> None:
    """An unknown execution must return the canonical 404."""
    response = client.get(
        "/api/v1/executions/does-not-exist/trace",
        headers={
            "X-API-Key": TEST_API_KEY,
        },
    )

    _assert_canonical_error(
        response,
        status_code=404,
        code="RESOURCE_NOT_FOUND",
        category="not_found",
    )


def test_validation_error_returns_canonical_422(
    real_auth: None,
) -> None:
    """An invalid request body must return the canonical 422."""
    response = client.post(
        "/api/v1/ask",
        headers={
            "X-API-Key": TEST_API_KEY,
        },
        json={
            "query": "",
        },
    )

    error = _assert_canonical_error(
        response,
        status_code=422,
        code="VALIDATION_ERROR",
        category="validation",
    )

    assert "Traceback" not in response.text
    assert "stacktrace" not in response.text.lower()
    assert error["details"]["errors"]


def test_unexpected_error_returns_canonical_500(
    real_auth: None,
) -> None:
    """An unexpected failure inside the app must return the canonical 500.

    FastAPI installs the generic ``Exception`` handler on
    ``ServerErrorMiddleware`` (not on ``ExceptionMiddleware``), and that
    middleware re-raises the exception after sending the response, so
    this test uses a client that does not re-raise: what matters here is
    the body the client actually receives.
    """
    def _boom():
        raise RuntimeError(
            "boom - internal detail that must never leak",
        )

    app.dependency_overrides[get_execution_trace_service] = _boom

    try:
        client_no_raise = TestClient(
            app,
            raise_server_exceptions=False,
        )

        response = client_no_raise.get(
            "/api/v1/executions/does-not-exist/trace",
            headers={
                "X-API-Key": TEST_API_KEY,
            },
        )
    finally:
        app.dependency_overrides.pop(
            get_execution_trace_service,
            None,
        )

    _assert_canonical_error(
        response,
        status_code=500,
        code="INTERNAL_ERROR",
        category="internal",
    )

    assert "boom" not in response.text
    assert "Traceback" not in response.text


def test_application_error_returns_canonical_500(
    real_auth: None,
) -> None:
    """An application error inside the app must return the canonical 500."""
    def _fail():
        raise ApplicationException(
            "trace store unavailable",
            component="trace",
        )

    app.dependency_overrides[get_execution_trace_service] = _fail

    try:
        response = client.get(
            "/api/v1/executions/does-not-exist/trace",
            headers={
                "X-API-Key": TEST_API_KEY,
            },
        )
    finally:
        app.dependency_overrides.pop(
            get_execution_trace_service,
            None,
        )

    error = _assert_canonical_error(
        response,
        status_code=500,
        code="APPLICATION_ERROR",
        category="internal",
    )

    assert error["details"]["component"] == "trace"
    assert "trace store unavailable" not in response.text
