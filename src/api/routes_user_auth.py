"""Cadastro/login/logout de usuario com sessao (gaps #346).

Cadastro e fechado por padrao para ninguem reivindicar a conta de
outro cliente: exige a chave da propria conta (quando
LLM_ACCOUNT_API_KEYS esta configurado), a chave global execute
(modo legado) ou uma sessao valida da mesma conta. Cadastro aberto
so com opt-in explicito do servidor
(LLM_ALLOW_OPEN_REGISTRATION=1), pensado para a etapa de convites/
beta; valor malformado falha fechado (503).

Login devolve apenas cookie HttpOnly (token nunca no corpo da
resposta nem em log). Apps nao-navegador podem reenviar o valor do
cookie no header X-Session-Token.
"""
from __future__ import annotations

import os
import threading
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.api.auth import (
    SESSION_COOKIE_NAME,
    account_api_keys,
    require_account_key,
    session_token_from_request,
    session_user_from_request,
    verify_api_key,
)
from src.api.dependencies import get_user_auth_store
from src.user_auth.store import (
    AuthStoreUnavailable,
    DuplicateUser,
    UserAuthStore,
    session_ttl_seconds,
)

router = APIRouter()

# Limite basico de login por (ip, e-mail): instancia unica, janela
# fixa de 1 minuto. Nao substitui um limitador distribuido.
_login_lock = threading.Lock()
_login_attempts: dict[str, tuple[int, int]] = {}
LOGIN_LIMIT_PER_MINUTE = 20


class RegisterBody(BaseModel):
    account: str
    email: str
    password: str


class LoginBody(BaseModel):
    email: str
    password: str


def _unavailable() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={"error": "SERVICE_UNAVAILABLE",
                "message": "User authentication is unavailable."})


def _open_registration() -> bool:
    raw = (os.environ.get("LLM_ALLOW_OPEN_REGISTRATION") or "").strip()
    if raw in ("", "0"):
        return False
    if raw == "1":
        return True
    raise _unavailable()


def _guard_registration(account: str, presented_key: str | None,
                        request: Request) -> None:
    if _open_registration():
        return
    user = session_user_from_request(request)
    if user is not None and user.get("account") == account:
        return
    if account_api_keys():
        # So a chave da propria conta cadastra usuarios nela.
        require_account_key(account, presented_key)
        return
    # Modo legado: cadastro e operacao do operador (chave execute).
    api_key = verify_api_key(presented_key=presented_key,
                             request=request)
    if api_key.scope != "execute":
        raise HTTPException(
            status_code=403,
            detail={"error": "FORBIDDEN",
                    "message": "Registration is not allowed."})


def _cookie_secure(request: Request) -> bool:
    raw = (os.environ.get("LLM_SESSION_COOKIE_SECURE") or "").strip()
    if raw == "1":
        return True
    if raw in ("", "0"):
        return request.url.scheme == "https"
    raise _unavailable()


def reset_login_attempts() -> None:
    """Limpa os contadores de login (testes hermeticos)."""
    with _login_lock:
        _login_attempts.clear()


def _check_login_rate(request: Request, email: str) -> None:
    client = request.client.host if request.client else "unknown"
    key = f"{client}\x00{(email or '').strip().lower()}"
    window = int(time.time() // 60)
    with _login_lock:
        stored_window, count = _login_attempts.get(key, (window, 0))
        if stored_window != window:
            stored_window, count = window, 0
        if count >= LOGIN_LIMIT_PER_MINUTE:
            raise HTTPException(
                status_code=429,
                detail={"error": "TOO_MANY_REQUESTS",
                        "message": "Too many login attempts."},
                headers={"Retry-After": "60"})
        _login_attempts[key] = (stored_window, count + 1)


@router.post("/api/v1/auth/register", status_code=201)
def register(body: RegisterBody, request: Request,
             x_api_key: str | None = Header(default=None),
             store: UserAuthStore = Depends(get_user_auth_store)):
    _guard_registration(body.account.strip(), x_api_key, request)
    try:
        user = store.register(body.account, body.email, body.password)
    except DuplicateUser:
        # Generico: nao confirma se o e-mail ja existe.
        raise HTTPException(
            status_code=409,
            detail={"error": "CONFLICT",
                    "message": "Registration could not be completed."},
        ) from None
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "VALIDATION_ERROR", "message": str(exc)},
        ) from exc
    except AuthStoreUnavailable:
        raise _unavailable() from None
    return {"id": user["id"], "account": user["account"],
            "email": user["email"]}


@router.post("/api/v1/auth/login")
def login(body: LoginBody, request: Request,
          store: UserAuthStore = Depends(get_user_auth_store)):
    _check_login_rate(request, body.email)
    try:
        result = store.authenticate(body.email, body.password)
        ttl = session_ttl_seconds()
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if result is None:
        # Generico: e-mail inexistente e senha errada sao iguais.
        raise HTTPException(
            status_code=401,
            detail={"error": "AUTHENTICATION_REQUIRED",
                    "message": "Invalid email or password."})
    response = JSONResponse({
        "id": result["id"],
        "account": result["account"],
        "email": result["email"],
        "expires_at": result["expires_at"],
    })
    response.set_cookie(
        SESSION_COOKIE_NAME,
        result["token"],
        max_age=ttl,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
        path="/",
    )
    return response


@router.post("/api/v1/auth/logout")
def logout(request: Request,
           store: UserAuthStore = Depends(get_user_auth_store)):
    token = session_token_from_request(request)
    try:
        revoked = store.revoke(token)
    except AuthStoreUnavailable:
        raise _unavailable() from None
    response = JSONResponse({"revoked": revoked})
    response.delete_cookie(
        SESSION_COOKIE_NAME, path="/", httponly=True,
        samesite="lax", secure=_cookie_secure(request))
    return response


@router.get("/api/v1/auth/me")
def me(request: Request):
    user = session_user_from_request(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "AUTHENTICATION_REQUIRED",
                    "message": "A valid session is required."})
    return {"id": user["id"], "account": user["account"],
            "email": user["email"], "expires_at": user["expires_at"]}
