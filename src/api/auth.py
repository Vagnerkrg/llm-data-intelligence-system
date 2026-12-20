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

import json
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
ACCOUNT_KEYS_ENV_VAR = "LLM_ACCOUNT_API_KEYS"
SESSION_COOKIE_NAME = "pa_session"
SESSION_HEADER_NAME = "X-Session-Token"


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


def account_api_keys() -> dict[str, str]:
    """Per-account keys from LLM_ACCOUNT_API_KEYS (JSON object).

    Gaps #346: each account gets its own key so a global key can no
    longer read another client's isolated learning base. Unset/empty
    keeps the legacy single-key behaviour (single-tenant/dev). A
    malformed value fails closed (503) instead of silently falling
    back to the global key. Key material is never logged/echoed.
    """
    raw = os.environ.get(ACCOUNT_KEYS_ENV_VAR) or ""
    if not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict) or not all(
        isinstance(k, str) and k and isinstance(v, str) and v
        for k, v in parsed.items()
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "SERVICE_UNAVAILABLE",
                "message": "Account authentication is misconfigured.",
            },
        )
    return parsed


def require_account_key(account: str, presented_key: str | None) -> None:
    """Bind an account-scoped request to that account's own key.

    No-op when per-account keys are not configured (legacy mode).
    When configured, only the exact account key passes: the global
    key, the read-only key and other accounts' keys are denied.
    """
    keys = account_api_keys()
    if not keys:
        return
    expected = keys.get(account)
    if expected is None or presented_key is None or not (
        secrets.compare_digest(presented_key, expected)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "FORBIDDEN",
                "message": "The API key does not belong to this account.",
            },
        )


def session_token_from_request(request: Request | None) -> str | None:
    """Token de sessao do cookie HttpOnly ou do header (apps)."""
    if request is None:
        return None
    return (request.cookies.get(SESSION_COOKIE_NAME)
            or request.headers.get(SESSION_HEADER_NAME))


def session_user_from_request(request: Request | None) -> dict | None:
    """Usuario da sessao valida, ou None. Falha fechado (503) se o
    armazenamento de usuarios estiver indisponivel/malformado."""
    token = session_token_from_request(request)
    if not token:
        return None
    from src.user_auth.store import AuthStoreUnavailable, UserAuthStore

    try:
        return UserAuthStore().session_user(token)
    except AuthStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "SERVICE_UNAVAILABLE",
                "message": "User authentication is unavailable.",
            },
        ) from None


def require_account_key_or_session(
        account: str, presented_key: str | None,
        request: Request | None = None) -> None:
    """Conta declarada: sessao da propria conta OU chave da conta.

    Gaps #346: sessao valida de outra conta recebe 403 (nunca cruza
    contas); sem sessao, vale exatamente a regra do #368
    (require_account_key, incluindo o modo legado sem chaves por
    conta). Sessao invalida/expirada nao autoriza nada.
    """
    user = session_user_from_request(request)
    if user is not None:
        if user.get("account") != account:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": "FORBIDDEN",
                    "message": "The session does not belong to "
                               "this account.",
                },
            )
        return
    require_account_key(account, presented_key)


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

    for account_id, account_key in account_api_keys().items():
        if secrets.compare_digest(presented_key, account_key):
            log_security_event(
                event=EVENT_AUTH_SUCCESS,
                outcome="allowed",
                request=request,
                key_id=f"account:{account_id}",
                key_present=True,
            )
            return ApiKey(scope="execute",
                          key_id=f"account:{account_id}")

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


def verify_api_key_or_session(
    presented_key: str | None = Depends(api_key_header),
    request: Request = None,
) -> ApiKey:
    """Chave de API valida OU sessao de usuario valida.

    Usado apenas nas rotas de produto do cliente (aprendizado
    isolado e /api/v1/ask); as demais rotas seguem exigindo chave
    de API. Sessao concede escopo execute somente nessas rotas e
    o cruzamento de conta continua barrado por
    require_account_key_or_session.
    """
    user = session_user_from_request(request)
    if user is not None:
        log_security_event(
            event=EVENT_AUTH_SUCCESS,
            outcome="allowed",
            request=request,
            key_id=f"session:{user.get('account')}",
            key_present=True,
        )
        return ApiKey(scope="execute",
                      key_id=f"session:{user.get('account')}")
    return verify_api_key(presented_key=presented_key, request=request)


def require_execute_scope_or_session(
    api_key: ApiKey = Depends(verify_api_key_or_session),
    request: Request = None,
) -> ApiKey:
    """Escopo execute via chave ou sessao (rotas do cliente)."""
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
                "message": "The API key does not have permission "
                           "to perform this operation.",
            },
        )
    return api_key
