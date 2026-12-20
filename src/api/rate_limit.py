"""Per-key fixed-window rate limiting for the V1 API.

V1.30 — Security & Governance (ADR-018-004, issue #175).

A single-instance, in-memory limiter: each resolved API key gets its own
fixed 60-second window of ``LLM_API_KEY_RATE_LIMIT_PER_MINUTE`` requests
(default 60). The limiter runs as a route dependency *after*
authentication (it depends on ``verify_api_key``), so unauthenticated
requests never consume quota. When the limit is exceeded it raises 429
``TOO_MANY_REQUESTS`` with a ``Retry-After`` header.

A distributed limiter (Redis) is out of scope for V1.30 and belongs to
the V1.32 cloud track.
"""

from __future__ import annotations

import math
import os
import threading
import time

from fastapi import Depends, HTTPException, Request, status

from src.api.auth import (
    ApiKey,
    verify_api_key,
    verify_api_key_or_session,
)
from src.api.security_audit import (
    EVENT_RATE_LIMIT_EXCEEDED,
    log_security_event,
)
from src.config.runtime import FEATURE_RATE_LIMITING, load_runtime_config


RATE_LIMIT_ENV_VAR = "LLM_API_KEY_RATE_LIMIT_PER_MINUTE"
DEFAULT_RATE_LIMIT_PER_MINUTE = 60
WINDOW_SECONDS = 60


_lock = threading.Lock()
_counters: dict[str, tuple[int, int]] = {}


def _limit_per_minute() -> int:
    """Read the configured limit; fall back to the default when invalid."""
    try:
        limit = int(
            os.environ.get(
                RATE_LIMIT_ENV_VAR,
                "",
            )
            or DEFAULT_RATE_LIMIT_PER_MINUTE
        )
    except ValueError:
        return DEFAULT_RATE_LIMIT_PER_MINUTE

    if limit < 1:
        return DEFAULT_RATE_LIMIT_PER_MINUTE

    return limit


def _current_window() -> int:
    """Fixed 60-second window, aligned to the wall clock."""
    return int(time.time() // WINDOW_SECONDS)


def reset_rate_limit_store() -> None:
    """Clear all counters (used by tests to keep the suite hermetic)."""
    with _lock:
        _counters.clear()


def _enforce_rate_limit(api_key: ApiKey,
                        request: Request = None) -> ApiKey:
    """Enforce the per-key request limit; raise 429 when exceeded.

    V1.32 (#155): the ``rate_limiting`` feature flag disables the
    limiter entirely when explicitly set to false (default: enabled).
    """
    if not load_runtime_config().is_feature_enabled(FEATURE_RATE_LIMITING):
        return api_key

    limit = _limit_per_minute()
    window = _current_window()

    with _lock:
        stored_window, count = _counters.get(
            api_key.key_id,
            (window, 0),
        )

        if stored_window != window:
            stored_window, count = window, 0

        if count >= limit:
            reset_in = (stored_window + 1) * WINDOW_SECONDS - time.time()
            retry_after = max(
                1,
                math.ceil(reset_in),
            )

            log_security_event(
                event=EVENT_RATE_LIMIT_EXCEEDED,
                outcome="denied",
                request=request,
                key_id=api_key.key_id,
                key_present=True,
            )

            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "error": "TOO_MANY_REQUESTS",
                    "message": "Rate limit exceeded. Try again later.",
                },
                headers={
                    "Retry-After": str(retry_after),
                },
            )

        _counters[api_key.key_id] = (stored_window, count + 1)

    return api_key


def check_rate_limit(
    api_key: ApiKey = Depends(verify_api_key),
    request: Request = None,
) -> ApiKey:
    """Limitador padrao: identidade = chave de API."""
    return _enforce_rate_limit(api_key, request)


def check_rate_limit_or_session(
    api_key: ApiKey = Depends(verify_api_key_or_session),
    request: Request = None,
) -> ApiKey:
    """Gaps #346: rotas do cliente aceitam sessao; o balde do
    limitador e a identidade resolvida (chave ou sessao:conta).
    As demais rotas seguem no check_rate_limit original."""
    return _enforce_rate_limit(api_key, request)
