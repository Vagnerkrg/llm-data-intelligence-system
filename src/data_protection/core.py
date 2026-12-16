"""Classification, redaction, masking and secure formatters (#96).

Secrets, credentials, tokens, API keys and auth data are always
redacted. Prompts/responses are never stored indiscriminately: by
default only length + hash metadata survive. Formatters never echo
the original sensitive value.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re

CLASSIFICATIONS = ("public", "internal", "confidential", "secret")
REDACTED = "[REDACTED]"
MASKED = "***"

_SECRET_KEYS = re.compile(
    r"(secret|password|passwd|credential|token|api[_-]?key|authorization|"
    r"auth|private[_-]?key|session|cookie|bearer)", re.I)
_CONFIDENTIAL_KEYS = re.compile(
    r"(email|phone|cpf|document|address|prompt|response|content|payload|"
    r"memory|knowledge|personal|salary|income)", re.I)
_INTERNAL_KEYS = re.compile(
    r"(trace|execution|correlation|request|user|account|tenant|model|"
    r"provider|latency|status)", re.I)
_TEXT_PATTERNS = [
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), r"\1" + REDACTED),
    (re.compile(r"(?i)\b(sk|pk|ghp|gho|xox[baprs])-[A-Za-z0-9_-]{8,}"),
     REDACTED),
    (re.compile(r"(?i)((?:api[_-]?key|token|secret|password|passwd|"
                r"authorization)\s*[:=]\s*)\S+"), r"\1" + REDACTED),
    (re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), REDACTED),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), MASKED + "@" + MASKED),
]


def classify_field(name: str) -> str:
    if _SECRET_KEYS.search(name or ""):
        return "secret"
    if _CONFIDENTIAL_KEYS.search(name or ""):
        return "confidential"
    if _INTERNAL_KEYS.search(name or ""):
        return "internal"
    return "public"


def mask_value(value) -> str:
    text = str(value)
    if len(text) <= 4:
        return MASKED
    return text[:2] + MASKED + text[-2:]


def redact_text(text: str) -> str:
    out = str(text or "")
    for pattern, replacement in _TEXT_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def _minimize(value):
    text = value if isinstance(value, str) else json.dumps(
        value, default=str)
    return {"redacted": True, "length": len(text),
            "sha256": hashlib.sha256(text.encode()).hexdigest()[:16]}


def redact_payload(payload, *, allow_content: bool = False):
    """Recursively redact by field classification (data minimization)."""
    if isinstance(payload, dict):
        out = {}
        for key, value in payload.items():
            level = classify_field(str(key))
            if level == "secret":
                out[key] = REDACTED
            elif level == "confidential" and not allow_content:
                out[key] = _minimize(value)
            elif isinstance(value, (dict, list)):
                out[key] = redact_payload(value, allow_content=allow_content)
            elif isinstance(value, str):
                out[key] = redact_text(value)
            else:
                out[key] = value
        return out
    if isinstance(payload, list):
        return [redact_payload(v, allow_content=allow_content)
                for v in payload]
    if isinstance(payload, str):
        return redact_text(payload)
    return payload


def sanitize_response(payload):
    """Public API view: secrets/confidential content never leave."""
    return redact_payload(payload, allow_content=False)


def sanitize_error(exc: BaseException) -> dict:
    return {"error_type": type(exc).__name__,
            "message": redact_text(str(exc))[:300]}


class SecureLoggingFormatter(logging.Formatter):
    def format(self, record):
        return redact_text(super().format(record))


def format_trace(trace: dict) -> dict:
    """Trace content control: metadata kept, content minimized."""
    return redact_payload(trace or {}, allow_content=False)


def format_event(event: dict) -> dict:
    return redact_payload(event or {}, allow_content=False)


def format_metrics(metrics: dict) -> dict:
    """Metrics carry numbers only -- sensitive payloads are dropped."""
    out = {}
    for key, value in (metrics or {}).items():
        if classify_field(str(key)) in ("secret", "confidential"):
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = value
    return out
