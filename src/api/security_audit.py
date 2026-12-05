"""Structured security audit logging for the V1 API.

V1.30 — Security & Governance (ADR-018-005, issue #172).

One structured audit event per security decision, emitted through the
project's existing ``StructuredLogger`` (JSON lines). The logger name is
``llm.security_audit``; filter on it (or on ``outcome: denied``) to see
every denied attempt.

An event never contains key material: not the presented key, not the
expected key, not a substring of either. The only key-related facts are
``key_id`` (``"full"`` / ``"readonly"`` — an identity, not material) and
``key_present`` (whether an ``X-API-Key`` header was sent at all).
"""

from __future__ import annotations

from fastapi import Request

from src.config.runtime import FEATURE_AUDIT_LOGGING, load_runtime_config
from src.logging.structured_logger import StructuredLogger


AUDIT_LOGGER_NAME = "llm.security_audit"

_audit_logger = StructuredLogger(
    AUDIT_LOGGER_NAME,
)


EVENT_AUTH_SUCCESS = "auth.success"
EVENT_AUTH_MISSING_KEY = "auth.missing_key"
EVENT_AUTH_INVALID_KEY = "auth.invalid_key"
EVENT_AUTH_UNCONFIGURED = "auth.unconfigured"
EVENT_AUTHZ_INSUFFICIENT_SCOPE = "authz.insufficient_scope"
EVENT_RATE_LIMIT_EXCEEDED = "rate_limit.exceeded"


def log_security_event(
    *,
    event: str,
    outcome: str,
    request: Request | None = None,
    key_id: str | None = None,
    key_present: bool | None = None,
) -> None:
    """Emit one structured audit event for a security decision.

    Allowed events go to INFO, denied events to WARNING, so denied
    attempts can be filtered on level. ``request`` is optional: direct
    calls without a request still log, with path/method as null.

    V1.32 (#155): the ``audit_logging`` feature flag disables audit
    emission entirely when explicitly set to false (default: enabled).
    Validation forbids disabling it in staging/production.
    """
    if not load_runtime_config().is_feature_enabled(FEATURE_AUDIT_LOGGING):
        return

    context: dict[str, object] = {
        "outcome": outcome,
        "path": request.url.path if request is not None else None,
        "method": request.method if request is not None else None,
        "execution_id": request.path_params.get("execution_id")
        if request is not None
        else None,
        "correlation_id": request.headers.get("X-Correlation-Id")
        if request is not None
        else None,
        "key_id": key_id,
        "key_present": key_present,
    }

    if outcome == "allowed":
        _audit_logger.info(
            event,
            context=context,
        )
    else:
        _audit_logger.warning(
            event,
            context=context,
        )
