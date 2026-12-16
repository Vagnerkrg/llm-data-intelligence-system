"""Tests for API input security (issue #94). Stdlib only."""
import asyncio
import json
import math

import pytest

from src.input_security.config import InputSecurityConfig
from src.input_security.middleware import InputSecurityMiddleware
from src.input_security.reports import summary_report
from src.input_security.validator import (
    InputSecurityError,
    sanitize_string,
    validate_value,
)

SMALL = InputSecurityConfig(
    max_body_bytes=64, max_json_bytes=32, max_query_params=2,
    max_query_value_length=4, max_path_length=8,
    max_header_value_length=64, max_depth=3, max_collection_items=3,
    max_string_length=5, max_total_nodes=10,
)


def code_of(value, config=SMALL):
    with pytest.raises(InputSecurityError) as exc:
        validate_value(value, config)
    return exc.value.code


def test_valid_nested_value_passes_unchanged():
    value = {"a": [1, 2.5, True, None, "ok"]}
    validate_value(value, InputSecurityConfig())
    assert value == {"a": [1, 2.5, True, None, "ok"]}


def test_deep_nesting_rejected():
    assert code_of({"a": {"b": {"c": {"d": 1}}}}) == "nesting_too_deep"


def test_collection_and_string_limits():
    assert code_of([1, 2, 3, 4]) == "collection_too_large"
    assert code_of("123456") == "string_too_long"


def test_input_amplification_rejected():
    config = InputSecurityConfig(max_total_nodes=5,
                                 max_collection_items=100)
    assert code_of([[1], [2], [3]], config) == "input_amplification"


def test_invalid_types_and_numbers():
    assert code_of(object()) == "invalid_type"
    assert code_of(math.inf) == "numeric_not_finite"
    assert code_of({1: "x"}) == "invalid_key_type"


def test_unicode_controls_rejected_and_sanitized():
    assert code_of("a\u202eb") == "forbidden_unicode_control"
    assert code_of("a\x00b") == "forbidden_control_character"
    assert sanitize_string("a\u202e\x00b") == "ab"
    validate_value("ação\nok", InputSecurityConfig())


def test_summary_report_has_limits_and_disclaimer():
    report = summary_report(SMALL)
    assert report["limits"]["max_json_bytes"] == 32
    assert "disclaimer" in report


def run_middleware(scope, body=b"", config=SMALL):
    seen = {}

    async def app(scope_, receive, send):
        message = await receive()
        seen["body"] = message.get("body", b"")
        payload = b'{"ok": true}'
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": payload})

    sent = []
    messages = [{"type": "http.request", "body": body,
                 "more_body": False}]

    async def receive():
        return messages.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(InputSecurityMiddleware(app, config)(scope, receive, send))
    status = sent[0]["status"]
    payload = json.loads(sent[1]["body"])
    return status, payload, seen


def scope(path="/ok", query=b"", headers=()):
    return {"type": "http", "path": path, "query_string": query,
            "headers": list(headers)}


def test_middleware_valid_json_reaches_app():
    status, payload, seen = run_middleware(
        scope(headers=[(b"content-type", b"application/json")]),
        body=b'{"a": 1}')
    assert status == 200 and payload == {"ok": True}
    assert seen["body"] == b'{"a": 1}'


def test_middleware_malformed_json_sanitized():
    status, payload, _ = run_middleware(
        scope(headers=[(b"content-type", b"application/json")]),
        body=b"{secret")
    assert status == 400
    assert payload["error"]["code"] == "malformed_json"
    assert "secret" not in json.dumps(payload)


def test_middleware_oversized_body_and_json():
    status, payload, _ = run_middleware(
        scope(headers=[(b"content-length", b"999")]))
    assert status == 413
    assert payload["error"]["code"] == "payload_too_large"
    status, _, _ = run_middleware(
        scope(headers=[(b"content-type", b"application/json")]),
        body=b'{"a": "' + b"x" * 40 + b'"}')
    assert status == 413


def test_middleware_query_path_header_limits():
    assert run_middleware(scope(path="/123456789"))[0] == 414
    assert run_middleware(scope(query=b"a=1&b=2&c=3"))[0] == 400
    assert run_middleware(scope(query=b"a=12345"))[0] == 400
    assert run_middleware(
        scope(headers=[(b"x-test", b"x"*65)]))[0] == 431


def test_middleware_structural_rejection_422():
    status, payload, _ = run_middleware(
        scope(headers=[(b"content-type", b"application/json")]),
        body=b'{"a":{"b":{"c":{"d":1}}}}')
    assert status == 422
    assert payload["error"]["code"] == "nesting_too_deep"
