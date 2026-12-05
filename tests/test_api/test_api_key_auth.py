"""Tests for V1.30 API key authentication (issue #171) and scopes (#174)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.auth import (
    API_KEY_ENV_VAR,
    READONLY_API_KEY_ENV_VAR,
    ApiKey,
    verify_api_key,
)
from src.api.error_handlers import http_exception_handler
from src.api.dependencies import (
    get_execution_service,
    get_execution_trace_service,
)
from src.api.routes import router
from src.application.execution_service import (
    ExecutionApplicationService,
)
from src.application.execution_trace_service import (
    ExecutionTraceApplicationService,
)
from src.observability.services.execution_trace import (
    ExecutionTraceService,
)


TEST_API_KEY = "test-api-key-171"
TEST_READONLY_KEY = "test-readonly-key-174"


class FakeContext:
    """Fake Agent Runtime execution context."""

    def __init__(
        self,
        *,
        execution_id: str = "exec-test-001",
        status: str = "completed",
        result=None,
        metadata=None,
    ):
        self.execution_id = execution_id
        self.status = status
        self.results = (
            result
            if result is not None
            else [
                {
                    "answer": "Resposta de teste",
                    "source": "test",
                }
            ]
        )
        self.metadata = metadata if metadata is not None else {}


class FakeRuntime:
    """Fake runtime used to isolate the application layer."""

    def __init__(
        self,
        context: FakeContext | None = None,
    ):
        self.context = context or FakeContext()
        self.observability = type(
            "Observability",
            (),
            {
                "trace_service": ExecutionTraceService(),
            },
        )()

        self.observability.trace = (
            self.observability.trace_service.get_trace
        )

    def execute(
        self,
        question: str,
    ):
        self.question = question
        return self.context

    def create_execution(
        self,
        execution_id: str,
    ) -> None:
        self.observability.trace_service.create_trace(
            execution_id=execution_id,
        )


def build_client(
    runtime: FakeRuntime,
) -> TestClient:
    """Build an isolated API client with fake services."""
    app = FastAPI()

    # V1.30 (#173): register the canonical error handlers, so the auth
    # tests assert the same error shape the real app returns.
    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,
    )

    app.include_router(
        router,
    )

    app.dependency_overrides[get_execution_service] = (
        lambda: ExecutionApplicationService(
            runtime=runtime,
        )
    )

    app.dependency_overrides[get_execution_trace_service] = (
        lambda: ExecutionTraceApplicationService(
            runtime=runtime,
        )
    )

    return TestClient(
        app,
    )


@pytest.fixture
def api_key_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configure the test API key for the duration of a test."""
    monkeypatch.setenv(
        API_KEY_ENV_VAR,
        TEST_API_KEY,
    )
    # No read-only key: these tests pin the #171 behavior.
    monkeypatch.delenv(
        READONLY_API_KEY_ENV_VAR,
        raising=False,
    )


@pytest.fixture
def api_keys_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configure both the full and the read-only test keys."""
    monkeypatch.setenv(
        API_KEY_ENV_VAR,
        TEST_API_KEY,
    )
    monkeypatch.setenv(
        READONLY_API_KEY_ENV_VAR,
        TEST_READONLY_KEY,
    )


@pytest.fixture
def api_key_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure no API key is configured for the duration of a test."""
    monkeypatch.delenv(
        API_KEY_ENV_VAR,
        raising=False,
    )


def test_missing_key_returns_401(
    api_key_configured: None,
) -> None:
    """A request without an API key must be rejected with 401."""
    client = build_client(
        FakeRuntime(),
    )

    response = client.post(
        "/api/v1/ask",
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )

    assert response.status_code == 401

    payload = response.json()

    assert "detail" not in payload
    assert payload["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert payload["error"]["category"] == "authentication"


def test_invalid_key_returns_403(
    api_key_configured: None,
) -> None:
    """A request with a wrong API key must be rejected with 403."""
    client = build_client(
        FakeRuntime(),
    )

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

    assert response.status_code == 403

    payload = response.json()

    assert "detail" not in payload
    assert payload["error"]["code"] == "FORBIDDEN"
    assert payload["error"]["category"] == "authorization"


def test_valid_key_allows_execution(
    api_key_configured: None,
) -> None:
    """A request with the valid API key must reach the handler."""
    client = build_client(
        FakeRuntime(),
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

    assert response.status_code == 200


def test_valid_key_allows_read_endpoints(
    api_key_configured: None,
) -> None:
    """A valid API key must allow read endpoints."""
    runtime = FakeRuntime()

    runtime.create_execution(
        "exec-auth-001",
    )

    client = build_client(
        runtime,
    )

    response = client.get(
        "/api/v1/executions/exec-auth-001",
        headers={
            "X-API-Key": TEST_API_KEY,
        },
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/executions/exec-auth-001/trace",
        headers={
            "X-API-Key": TEST_API_KEY,
        },
    )

    assert response.status_code == 200


def test_missing_key_on_read_endpoint_returns_401(
    api_key_configured: None,
) -> None:
    """Read endpoints must also require an API key."""
    client = build_client(
        FakeRuntime(),
    )

    response = client.get(
        "/api/v1/executions/exec-auth-001",
    )

    assert response.status_code == 401


def test_unconfigured_key_returns_503(
    api_key_unconfigured: None,
) -> None:
    """Without a configured key the API must fail closed with 503."""
    client = build_client(
        FakeRuntime(),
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

    assert response.status_code == 503

    payload = response.json()

    assert "detail" not in payload
    assert payload["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert payload["error"]["category"] == "infrastructure"


def test_error_bodies_never_contain_key_material(
    api_key_configured: None,
) -> None:
    """Error responses must never echo key material."""
    client = build_client(
        FakeRuntime(),
    )

    for headers in (
        {},
        {"X-API-Key": "wrong-key"},
        {"X-API-Key": TEST_API_KEY[:5]},
    ):
        response = client.post(
            "/api/v1/ask",
            headers=headers,
            json={
                "query": "test query",
                "context": {},
                "options": {},
            },
        )

        assert TEST_API_KEY not in response.text
        assert "wrong-key" not in response.text


def test_legacy_ask_works_without_key(
    api_key_configured: None,
) -> None:
    """The legacy /ask endpoint stays unprotected by design."""
    from src.api.dependencies import get_intelligence_system
    from src.core.interfaces.response import IntelligenceResponse

    class FakeSystem:
        """Fake legacy intelligence runtime."""

        def ask(
            self,
            question: str,
        ):
            return IntelligenceResponse(
                answer="Resposta de teste",
                source="test",
            )

    app = FastAPI()

    app.include_router(
        router,
    )

    app.dependency_overrides[get_intelligence_system] = (
        lambda: FakeSystem()
    )

    client = TestClient(
        app,
    )

    response = client.post(
        "/ask",
        json={
            "question": "Olá",
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "answer": "Resposta de teste",
        "source": "test",
        "confidence": None,
        "metadata": {},
    }


def test_verify_api_key_returns_execute_scope(
    api_key_configured: None,
) -> None:
    """The full key grants the execute scope."""
    api_key = verify_api_key(
        TEST_API_KEY,
    )

    assert isinstance(
        api_key,
        ApiKey,
    )

    assert api_key.scope == "execute"


def test_readonly_key_allows_read_endpoints(
    api_keys_configured: None,
) -> None:
    """A read-only key must allow read endpoints."""
    runtime = FakeRuntime()

    runtime.create_execution(
        "exec-auth-174",
    )

    client = build_client(
        runtime,
    )

    response = client.get(
        "/api/v1/executions/exec-auth-174",
        headers={
            "X-API-Key": TEST_READONLY_KEY,
        },
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/executions/exec-auth-174/trace",
        headers={
            "X-API-Key": TEST_READONLY_KEY,
        },
    )

    assert response.status_code == 200


def test_readonly_key_cannot_execute(
    api_keys_configured: None,
) -> None:
    """A read-only key must be denied on POST /api/v1/ask with 403."""
    client = build_client(
        FakeRuntime(),
    )

    response = client.post(
        "/api/v1/ask",
        headers={
            "X-API-Key": TEST_READONLY_KEY,
        },
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )

    assert response.status_code == 403

    payload = response.json()

    assert payload["error"]["code"] == "FORBIDDEN"
    assert payload["error"]["category"] == "authorization"

    # The denial must not reveal which keys exist.
    assert TEST_API_KEY not in response.text
    assert TEST_READONLY_KEY not in response.text


def test_full_key_allows_execution_with_readonly_configured(
    api_keys_configured: None,
) -> None:
    """Configuring a read-only key must not break the full key."""
    client = build_client(
        FakeRuntime(),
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

    assert response.status_code == 200


def test_readonly_key_unconfigured_returns_403_on_execute(
    api_key_configured: None,
) -> None:
    """Without a read-only key configured, only the full key executes."""
    client = build_client(
        FakeRuntime(),
    )

    response = client.post(
        "/api/v1/ask",
        headers={
            "X-API-Key": TEST_READONLY_KEY,
        },
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )

    assert response.status_code == 403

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

    assert response.status_code == 200


def test_verify_api_key_returns_read_scope(
    api_keys_configured: None,
) -> None:
    """The read-only key grants the read scope."""
    api_key = verify_api_key(
        TEST_READONLY_KEY,
    )

    assert isinstance(
        api_key,
        ApiKey,
    )

    assert api_key.scope == "read"
