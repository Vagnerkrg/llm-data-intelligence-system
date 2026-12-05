"""API key authentication for the V1 API.

V1.30 — Security & Governance (ADR-018-001, issue #171).

A single shared API key, read from the ``LLM_API_KEY`` environment variable
at request time, protects every ``/api/v1/*`` endpoint. The legacy
``POST /ask`` endpoint stays unprotected by design (deprecated).

Failure modes are fail closed:

- key not configured -> 503 SERVICE_UNAVAILABLE;
- key missing from the request -> 401 AUTHENTICATION_REQUIRED;
- key present but invalid -> 403 FORBIDDEN.

Key material is never echoed in error messages or logs.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader


API_KEY_HEADER_NAME = "X-API-Key"
API_KEY_ENV_VAR = "LLM_API_KEY"


@dataclass(frozen=True)
class ApiKey:
    """A validated API key and the scope it grants."""

    scope: str = "execute"


api_key_header = APIKeyHeader(
    name=API_KEY_HEADER_NAME,
    auto_error=False,
)


def _expected_api_key() -> str | None:
    """Read the configured full-access API key at request time."""
    return os.environ.get(API_KEY_ENV_VAR) or None


def verify_api_key(
    presented_key: str | None = Depends(api_key_header),
) -> ApiKey:
    """Require a valid API key on protected endpoints."""
    expected_key = _expected_api_key()

    if expected_key is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "SERVICE_UNAVAILABLE",
                "message": "API authentication is not configured.",
            },
        )

    if presented_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": "AUTHENTICATION_REQUIRED",
                "message": "A valid API key is required.",
            },
        )

    if not secrets.compare_digest(
        presented_key,
        expected_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "FORBIDDEN",
                "message": "The provided API key is not valid.",
            },
        )

    return ApiKey(
        scope="execute",
    )
