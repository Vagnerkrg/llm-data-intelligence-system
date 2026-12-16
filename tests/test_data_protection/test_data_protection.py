"""Tests for data protection & secure logging (#96). Fake values only."""
import logging
from datetime import datetime, timedelta, timezone

import pytest

from src.data_protection.config import DataProtectionConfig
from src.data_protection.core import (SecureLoggingFormatter,
                                      classify_field, format_metrics,
                                      format_trace, mask_value,
                                      redact_payload, redact_text,
                                      sanitize_error, sanitize_response)
from src.data_protection.platform import (CAPABILITIES, SURFACES,
                                          DataProtectionPlatform)
from src.data_protection.store import JsonlStore

FAKE = "fake-value-for-tests-only"


def platform(tmp_path):
    return DataProtectionPlatform(
        DataProtectionConfig(store_path=str(tmp_path / "dp.jsonl")),
        store=JsonlStore(str(tmp_path / "dp.jsonl")))


def full_payload():
    items = [{"name": f"item-{i}", "surface": surface,
              "classification": level}
             for i, (surface, level) in enumerate(
                 zip(SURFACES * 2,
                     ["public", "internal", "confidential", "secret"] * 4))]
    return {"declared_by": "dev", "approved_by": "reviewer",
            "declared_at": datetime.now(timezone.utc).isoformat(),
            "items": items, "capabilities": list(CAPABILITIES),
            "retention_days": 90}


def test_classification_levels():
    assert classify_field("api_key") == "secret"
    assert classify_field("authorization") == "secret"
    assert classify_field("prompt") == "confidential"
    assert classify_field("execution_id") == "internal"
    assert classify_field("title") == "public"


def test_redact_text_secrets_and_pii():
    out = redact_text(f"token={FAKE} mail a@b.com cpf 123.456.789-09")
    assert FAKE not in out and "a@b.com" not in out
    assert "123.456.789-09" not in out


def test_redact_payload_minimizes_content():
    out = redact_payload({"api_key": FAKE, "prompt": "hello world",
                          "status": "ok", "nested": {"token": FAKE}})
    assert out["api_key"] == "[REDACTED]"
    assert out["nested"]["token"] == "[REDACTED]"
    assert out["prompt"]["redacted"] is True
    assert "hello" not in str(out)
    assert out["status"] == "ok"


def test_masking():
    assert mask_value("abcd") == "***"
    assert FAKE not in mask_value(FAKE)


def test_sanitize_response_and_error():
    assert FAKE not in str(sanitize_response({"secret": FAKE}))
    err = sanitize_error(ValueError(f"failed token={FAKE}"))
    assert FAKE not in err["message"]


def test_secure_logging_formatter():
    record = logging.LogRecord("x", logging.INFO, __file__, 1,
                               f"key api_key={FAKE}", (), None)
    assert FAKE not in SecureLoggingFormatter().format(record)


def test_trace_and_metrics_formatters():
    trace = format_trace({"execution_id": "e1", "prompt": "hi",
                          "token": FAKE})
    assert trace["token"] == "[REDACTED]" and "hi" != trace["prompt"]
    metrics = format_metrics({"latency_ms": 12, "prompt": "hi",
                              "api_key": FAKE, "label": "x"})
    assert metrics == {"latency_ms": 12}


def test_empty_is_insufficient_data(tmp_path):
    gate = platform(tmp_path).gate()
    assert gate["status"] == "insufficient data" and not gate["ready"]


def test_full_declaration_ready(tmp_path):
    p = platform(tmp_path)
    p.declare(full_payload())
    assert p.gate()["ready"] is True


def test_prompt_logging_blocks(tmp_path):
    p = platform(tmp_path)
    payload = full_payload()
    payload["prompt_logging"] = True
    p.declare(payload)
    assert not p.gate()["ready"]


def test_independent_approval_and_stale(tmp_path):
    p = platform(tmp_path)
    payload = full_payload()
    payload["approved_by"] = "dev"
    payload["declared_at"] = (datetime.now(timezone.utc)
                              - timedelta(days=999)).isoformat()
    p.declare(payload)
    blockers = " ".join(p.gate()["blockers"])
    assert "independent approval" in blockers and "stale" in blockers


def test_declaration_rejects_secret_values(tmp_path):
    p = platform(tmp_path)
    payload = full_payload()
    payload["note"] = f"api_key={FAKE}"
    with pytest.raises(ValueError):
        p.declare(payload)


def test_invalid_item_rejected(tmp_path):
    p = platform(tmp_path)
    with pytest.raises(ValueError):
        p.declare({"items": [{"name": "x", "surface": "nope",
                              "classification": "public"}]})


def test_summary_metadata_only(tmp_path):
    p = platform(tmp_path)
    p.declare(full_payload())
    summary = p.summary()
    assert summary["items_declared"] > 0
    assert summary["prompt_logging"] is False
