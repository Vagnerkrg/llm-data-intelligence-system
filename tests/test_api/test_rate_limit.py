"""Tests for per-key rate limiting and security headers (V1.30 #175).

Rate-limit tests use the isolated app builder from
``test_api_key_auth`` (fake services, real auth chain, canonical error
handler), so a 200 is deterministic. Security-header tests use the real
app, because the middleware lives in ``src/api/app.py``.
"""

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.auth import (
    API_KEY_ENV_VAR,
    READONLY_API_KEY_ENV_VAR,
    ApiKey,
    verify_api_key,
    verify_api_key_or_session,
)
from src.api.rate_limit import (
    DEFAULT_RATE_LIMIT_PER_MINUTE,
    RATE_LIMIT_ENV_VAR,
    _limit_per_minute,
)
from src.api.security_headers import SECURITY_HEADERS
from tests.test_api.test_api_key_auth import (
    TEST_API_KEY,
    TEST_READONLY_KEY,
    FakeRuntime,
    build_client,
)


real_app_client = TestClient(
    app,
)


@pytest.fixture
def small_limit(
    monkeypatch: pytest.MonkeyPatch,
):
    """Configure both test keys and a small rate limit (3/min)."""
    monkeypatch.setenv(
        API_KEY_ENV_VAR,
        TEST_API_KEY,
    )
    monkeypatch.setenv(
        READONLY_API_KEY_ENV_VAR,
        TEST_READONLY_KEY,
    )
    monkeypatch.setenv(
        RATE_LIMIT_ENV_VAR,
        "3",
    )


@pytest.fixture
def real_auth(
    monkeypatch: pytest.MonkeyPatch,
):
    """Use the real API key check on the real app (no override)."""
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


def _post_ask(
    client,
    *,
    key: str,
):
    """POST /api/v1/ask with a key."""
    return client.post(
        "/api/v1/ask",
        headers={
            "X-API-Key": key,
        },
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )


def _assert_security_headers(
    response,
) -> None:
    """All four security headers must be present with the exact values."""
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value


def test_burst_above_limit_returns_429(
    small_limit: None,
) -> None:
    """Requests above the limit return 429 with Retry-After."""
    client = build_client(
        FakeRuntime(),
    )

    for _ in range(3):
        response = _post_ask(
            client,
            key=TEST_API_KEY,
        )

        assert response.status_code == 200

    for _ in range(2):
        response = _post_ask(
            client,
            key=TEST_API_KEY,
        )

        assert response.status_code == 429

        payload = response.json()

        assert "detail" not in payload
        assert payload["error"]["code"] == "TOO_MANY_REQUESTS"
        assert payload["error"]["category"] == "rate_limit"

        retry_after = response.headers["Retry-After"]

        assert int(retry_after) >= 1
        assert int(retry_after) <= 60


def test_under_limit_returns_200(
    small_limit: None,
) -> None:
    """Requests within the limit succeed."""
    client = build_client(
        FakeRuntime(),
    )

    for _ in range(2):
        response = _post_ask(
            client,
            key=TEST_API_KEY,
        )

        assert response.status_code == 200


def test_different_keys_have_independent_counters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The full key and the read-only key have separate quotas."""
    monkeypatch.setenv(
        API_KEY_ENV_VAR,
        TEST_API_KEY,
    )
    monkeypatch.setenv(
        READONLY_API_KEY_ENV_VAR,
        TEST_READONLY_KEY,
    )
    monkeypatch.setenv(
        RATE_LIMIT_ENV_VAR,
        "2",
    )

    runtime = FakeRuntime()

    runtime.create_execution(
        "exec-rate-001",
    )

    client = build_client(
        runtime,
    )

    for key in (TEST_API_KEY, TEST_READONLY_KEY):
        for _ in range(2):
            response = client.get(
                "/api/v1/executions/exec-rate-001/trace",
                headers={
                    "X-API-Key": key,
                },
            )

            assert response.status_code == 200

    for key in (TEST_API_KEY, TEST_READONLY_KEY):
        response = client.get(
            "/api/v1/executions/exec-rate-001/trace",
            headers={
                "X-API-Key": key,
            },
        )

        assert response.status_code == 429
        assert response.json()["error"]["code"] == "TOO_MANY_REQUESTS"


def test_unauthenticated_requests_do_not_consume_quota(
    small_limit: None,
) -> None:
    """401s happen before the limiter, so they never consume quota."""
    client = build_client(
        FakeRuntime(),
    )

    for _ in range(5):
        response = client.post(
            "/api/v1/ask",
            json={
                "query": "test query",
                "context": {},
                "options": {},
            },
        )

        assert response.status_code == 401

    # The full key still has its whole quota.
    for _ in range(3):
        response = _post_ask(
            client,
            key=TEST_API_KEY,
        )

        assert response.status_code == 200


def test_limit_defaults_to_60_and_ignores_invalid_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing, non-numeric or non-positive limits fall back to 60."""
    monkeypatch.delenv(
        RATE_LIMIT_ENV_VAR,
        raising=False,
    )

    assert _limit_per_minute() == DEFAULT_RATE_LIMIT_PER_MINUTE
    assert DEFAULT_RATE_LIMIT_PER_MINUTE == 60

    monkeypatch.setenv(
        RATE_LIMIT_ENV_VAR,
        "not-a-number",
    )

    assert _limit_per_minute() == 60

    monkeypatch.setenv(
        RATE_LIMIT_ENV_VAR,
        "0",
    )

    assert _limit_per_minute() == 60

    monkeypatch.setenv(
        RATE_LIMIT_ENV_VAR,
        "5",
    )

    assert _limit_per_minute() == 5


def test_security_headers_on_success_response() -> None:
    """A success response carries the four security headers."""
    response = real_app_client.get(
        "/openapi.json",
    )

    assert response.status_code == 200

    _assert_security_headers(
        response,
    )


def test_security_headers_on_error_response(
    real_auth: None,
) -> None:
    """An error response carries the four security headers."""
    response = real_app_client.get(
        "/api/v1/executions/does-not-exist/trace",
        headers={
            "X-API-Key": TEST_API_KEY,
        },
    )

    assert response.status_code == 404

    _assert_security_headers(
        response,
    )


def test_security_headers_on_unauthorized_response(
    real_auth: None,
) -> None:
    """An authentication error carries the four security headers."""
    response = real_app_client.get(
        "/api/v1/executions/does-not-exist/trace",
    )

    assert response.status_code == 401

    _assert_security_headers(
        response,
    )


def test_api_key_override_still_reports_full_key_id() -> None:
    """Test overrides that build ApiKey(scope='execute') keep key_id 'full'."""
    assert ApiKey(
        scope="execute",
    ).key_id == "full"
