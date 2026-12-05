"""API key authentication for the V1 API.

V1.30 — Security & Governance (ADR-018-001, issue #171; scopes in
ADR-018-003, issue #174).

Two API keys, read from the environment at request time, protect every
``/api/v1/*`` endpoint. The legacy ``POST /ask`` endpoint stays
unprotected by design (deprecated).

- ``LLM_API_KEY``: full-access key, scope ``execute``.
- ``LLM_API_KEY_READONLY`` (optional): read-only key, scope ``read``.
  It can observe executions but cannot trigger new ones.

Failure modes are fail closed:

- full key not configured -> 503 SERVICE_UNAVAILABLE;
- key missing from the request -> 401 AUTHENTICATION_REQUIRED;
- key present but invalid -> 403 FORBIDDEN;
- read-only key used where ``execute`` is required -> 403 FORBIDDEN.

Key material is never echoed in error messages or logs.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader

from src.api.security_audit import (
    EVENT_AUTH_INVALID_KEY,
    EVENT_AUTH_MISSING_KEY,
    EVENT_AUTH_SUCCESS,
    EVENT_AUTH_UNCONFIGURED,
    EVENT_AUTHZ_INSUFFICIENT_SCOPE,
    log_security_event,
)


API_KEY_HEADER_NAME = "X-API-Key"
API_KEY_ENV_VAR = "LLM_API_KEY"
READONLY_API_KEY_ENV_VAR = "LLM_API_KEY_READONLY"


@dataclass(frozen=True)
class ApiKey:
    """A validated API key and the scope it grants."""

    scope: str = "execute"
    # Identity of the key ("full" or "readonly"); the rate limiter (#175)
    # buckets per key, not per scope.
    key_id: str = "full"


api_key_header = APIKeyHeader(
    name=API_KEY_HEADER_NAME,
    auto_error=False,
)


def _expected_api_key() -> str | None:
    """Read the configured full-access API key at request time."""
    return os.environ.get(API_KEY_ENV_VAR) or None


def _expected_readonly_api_key() -> str | None:
    """Read the configured read-only API key at request time."""
    return os.environ.get(READONLY_API_KEY_ENV_VAR) or None


def verify_api_key(
    presented_key: str | None = Depends(api_key_header),
    request: Request = None,
) -> ApiKey:
    """Require a valid API key on protected endpoints.

    The full key grants the ``execute`` scope; the read-only key (when
    configured) grants the ``read`` scope. A key matching both grants
    ``execute``. Every decision emits one audit event (#172); no key
    material is ever logged.
    """
    expected_key = _expected_api_key()

    if expected_key is None:
        log_security_event(
            event=EVENT_AUTH_UNCONFIGURED,
            outcome="denied",
            request=request,
            key_present=presented_key is not None,
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "SERVICE_UNAVAILABLE",
                "message": "API authentication is not configured.",
            },
        )

    if presented_key is None:
        log_security_event(
            event=EVENT_AUTH_MISSING_KEY,
            outcome="denied",
            request=request,
            key_present=False,
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": "AUTHENTICATION_REQUIRED",
                "message": "A valid API key is required.",
            },
        )

    if secrets.compare_digest(
        presented_key,
        expected_key,
    ):
        log_security_event(
            event=EVENT_AUTH_SUCCESS,
            outcome="allowed",
            request=request,
            key_id="full",
            key_present=True,
        )

        return ApiKey(
            scope="execute",
            key_id="full",
        )

    expected_readonly_key = _expected_readonly_api_key()

    if expected_readonly_key is not None and secrets.compare_digest(
        presented_key,
        expected_readonly_key,
    ):
        log_security_event(
            event=EVENT_AUTH_SUCCESS,
            outcome="allowed",
            request=request,
            key_id="readonly",
            key_present=True,
        )

        return ApiKey(
            scope="read",
            key_id="readonly",
        )

    log_security_event(
        event=EVENT_AUTH_INVALID_KEY,
        outcome="denied",
        request=request,
        key_present=True,
    )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "error": "FORBIDDEN",
            "message": "The provided API key is not valid.",
        },
    )


def require_execute_scope(
    api_key: ApiKey = Depends(verify_api_key),
    request: Request = None,
) -> ApiKey:
    """Require the ``execute`` scope (full-access key).

    A read-only key is denied with 403. The message does not reveal
    which keys exist or which scope the presented key has.
    """
    if api_key.scope != "execute":
        log_security_event(
            event=EVENT_AUTHZ_INSUFFICIENT_SCOPE,
            outcome="denied",
            request=request,
            key_id=api_key.key_id,
            key_present=True,
        )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "FORBIDDEN",
                "message": "The API key does not have permission to perform this operation.",
            },
        )

    return api_key
