"""Tests for structured security audit logging (V1.30 #172).

Every security decision emits exactly one JSON audit event on the
``llm.security_audit`` logger. These tests capture the logs and assert
the events — and that no key material ever appears in them.
"""

import json
import logging

import pytest

from src.api.auth import (
    API_KEY_ENV_VAR,
    READONLY_API_KEY_ENV_VAR,
)
from src.api.rate_limit import RATE_LIMIT_ENV_VAR
from src.api.security_audit import (
    AUDIT_LOGGER_NAME,
    EVENT_AUTH_INVALID_KEY,
    EVENT_AUTH_MISSING_KEY,
    EVENT_AUTH_SUCCESS,
    EVENT_AUTH_UNCONFIGURED,
    EVENT_AUTHZ_INSUFFICIENT_SCOPE,
    EVENT_RATE_LIMIT_EXCEEDED,
)
from tests.test_api.test_api_key_auth import (
    TEST_API_KEY,
    TEST_READONLY_KEY,
    FakeRuntime,
    build_client,
)


@pytest.fixture(autouse=True)
def _capture_audit_logs(
    caplog: pytest.LogCaptureFixture,
):
    """Capture the audit logger at INFO (denials log at WARNING)."""
    caplog.set_level(
        logging.INFO,
        logger=AUDIT_LOGGER_NAME,
    )


@pytest.fixture
def both_keys(
    monkeypatch: pytest.MonkeyPatch,
):
    """Configure both the full and the read-only test keys."""
    monkeypatch.setenv(
        API_KEY_ENV_VAR,
        TEST_API_KEY,
    )
    monkeypatch.setenv(
        READONLY_API_KEY_ENV_VAR,
        TEST_READONLY_KEY,
    )


def _audit_events(
    caplog: pytest.LogCaptureFixture,
) -> list[dict]:
    """Parse the audit events captured from the audit logger."""
    events = []

    for record in caplog.records:
        if record.name == AUDIT_LOGGER_NAME:
            events.append(
                json.loads(
                    record.getMessage(),
                ),
            )

    return events


def _events_of_type(
    caplog: pytest.LogCaptureFixture,
    event_type: str,
) -> list[dict]:
    """Audit events of one type, in capture order."""
    return [
        event
        for event in _audit_events(caplog)
        if event["event"] == event_type
    ]


def _assert_event_shape(
    event: dict,
    *,
    event_type: str,
    outcome: str,
    path: str,
    method: str,
) -> None:
    """Assert the audit field contract for one event."""
    assert event["event"] == event_type
    assert event["outcome"] == outcome
    assert event["path"] == path
    assert event["method"] == method
    assert event["timestamp"]
    assert event["level"] in {"INFO", "WARNING"}


def _assert_no_key_material(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """No key value may appear in any captured log line."""
    assert TEST_API_KEY not in caplog.text
    assert TEST_READONLY_KEY not in caplog.text
    assert "wrong-key" not in caplog.text


def test_missing_key_emits_audit_event(
    both_keys: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A request without a key logs one missing-key denial."""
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

    events = _events_of_type(
        caplog,
        EVENT_AUTH_MISSING_KEY,
    )

    assert len(events) == 1

    _assert_event_shape(
        events[0],
        event_type=EVENT_AUTH_MISSING_KEY,
        outcome="denied",
        path="/api/v1/ask",
        method="POST",
    )

    assert events[0]["key_present"] is False
    assert events[0]["key_id"] is None
    assert events[0]["level"] == "WARNING"

    _assert_no_key_material(
        caplog,
    )


def test_invalid_key_emits_audit_event(
    both_keys: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A request with a wrong key logs one invalid-key denial."""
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

    events = _events_of_type(
        caplog,
        EVENT_AUTH_INVALID_KEY,
    )

    assert len(events) == 1

    _assert_event_shape(
        events[0],
        event_type=EVENT_AUTH_INVALID_KEY,
        outcome="denied",
        path="/api/v1/ask",
        method="POST",
    )

    assert events[0]["key_present"] is True
    assert events[0]["key_id"] is None

    _assert_no_key_material(
        caplog,
    )


def test_valid_key_emits_auth_success(
    both_keys: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A request with the full key logs one auth success."""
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

    events = _audit_events(
        caplog,
    )

    assert len(events) == 1

    _assert_event_shape(
        events[0],
        event_type=EVENT_AUTH_SUCCESS,
        outcome="allowed",
        path="/api/v1/ask",
        method="POST",
    )

    assert events[0]["key_id"] == "full"
    assert events[0]["key_present"] is True
    assert events[0]["level"] == "INFO"

    _assert_no_key_material(
        caplog,
    )


def test_readonly_key_on_execute_emits_scope_denial(
    both_keys: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A read-only key on POST /api/v1/ask logs one scope denial."""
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

    # The auth itself succeeded (read scope) and then the scope gate
    # denied it: exactly one event of each type.
    success = _events_of_type(
        caplog,
        EVENT_AUTH_SUCCESS,
    )

    assert len(success) == 1
    assert success[0]["key_id"] == "readonly"

    denials = _events_of_type(
        caplog,
        EVENT_AUTHZ_INSUFFICIENT_SCOPE,
    )

    assert len(denials) == 1

    _assert_event_shape(
        denials[0],
        event_type=EVENT_AUTHZ_INSUFFICIENT_SCOPE,
        outcome="denied",
        path="/api/v1/ask",
        method="POST",
    )

    assert denials[0]["key_id"] == "readonly"

    _assert_no_key_material(
        caplog,
    )


def test_rate_limit_emits_audit_event(
    both_keys: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A rate-limit rejection logs one rate-limit event."""
    monkeypatch.setenv(
        RATE_LIMIT_ENV_VAR,
        "2",
    )

    client = build_client(
        FakeRuntime(),
    )

    for _ in range(2):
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

    assert response.status_code == 429

    events = _events_of_type(
        caplog,
        EVENT_RATE_LIMIT_EXCEEDED,
    )

    assert len(events) == 1

    _assert_event_shape(
        events[0],
        event_type=EVENT_RATE_LIMIT_EXCEEDED,
        outcome="denied",
        path="/api/v1/ask",
        method="POST",
    )

    assert events[0]["key_id"] == "full"

    _assert_no_key_material(
        caplog,
    )


def test_unconfigured_key_emits_audit_event(
    both_keys: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without a configured key, the 503 logs one unconfigured event."""
    monkeypatch.delenv(
        API_KEY_ENV_VAR,
        raising=False,
    )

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

    events = _events_of_type(
        caplog,
        EVENT_AUTH_UNCONFIGURED,
    )

    assert len(events) == 1

    _assert_event_shape(
        events[0],
        event_type=EVENT_AUTH_UNCONFIGURED,
        outcome="denied",
        path="/api/v1/ask",
        method="POST",
    )

    assert events[0]["key_present"] is True

    _assert_no_key_material(
        caplog,
    )


def test_audit_event_carries_execution_id(
    both_keys: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Events on execution routes carry the execution id from the path."""
    runtime = FakeRuntime()

    runtime.create_execution(
        "exec-audit-001",
    )

    client = build_client(
        runtime,
    )

    response = client.get(
        "/api/v1/executions/exec-audit-001/trace",
        headers={
            "X-API-Key": TEST_API_KEY,
        },
    )

    assert response.status_code == 200

    events = _events_of_type(
        caplog,
        EVENT_AUTH_SUCCESS,
    )

    assert len(events) == 1

    assert events[0]["path"] == "/api/v1/executions/exec-audit-001/trace"
    assert events[0]["method"] == "GET"
    assert events[0]["execution_id"] == "exec-audit-001"

    _assert_no_key_material(
        caplog,
    )


def test_audit_event_carries_correlation_id(
    both_keys: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A client correlation id header is carried into the audit event."""
    client = build_client(
        FakeRuntime(),
    )

    response = client.post(
        "/api/v1/ask",
        headers={
            "X-API-Key": TEST_API_KEY,
            "X-Correlation-Id": "corr-audit-001",
        },
        json={
            "query": "test query",
            "context": {},
            "options": {},
        },
    )

    assert response.status_code == 200

    events = _events_of_type(
        caplog,
        EVENT_AUTH_SUCCESS,
    )

    assert len(events) == 1
    assert events[0]["correlation_id"] == "corr-audit-001"

    _assert_no_key_material(
        caplog,
    )
