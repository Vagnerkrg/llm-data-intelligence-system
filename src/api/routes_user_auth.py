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

Recuperacao de senha: solicitacao com resposta generica identica
exista ou nao o e-mail. O token so sai pelo canal de entrega
configurado no servidor (callback registrado por
set_password_reset_delivery + LLM_PASSWORD_RESET_DELIVERY_ENABLED=1);
sem canal configurado, nenhum token e emitido (fail-closed) e a
resposta continua generica. Nenhum provedor de e-mail real esta
ligado nesta camada: isso exige aprovacao do dono (gap posterior).
Token nunca aparece em resposta, log ou armazenamento em claro.

Verificacao de e-mail: mesmo padrao (resposta generica, token so
pelo canal configurado + LLM_EMAIL_VERIFICATION_DELIVERY_ENABLED=1,
fail-closed sem canal). A exigencia de e-mail verificado para
login/sessao e opt-in do servidor
(LLM_REQUIRE_EMAIL_VERIFICATION=1) e vem desligada por padrao
para nao trancar o beta atual; ligar em producao multi-cliente
e decisao do dono apos existir provedor de entrega aprovado.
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
    DemoLimitExceeded,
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

# Limites basicos da recuperacao (instancia unica, janela fixa).
_reset_lock = threading.Lock()
_reset_attempts: dict[str, tuple[int, int]] = {}
RESET_REQUEST_LIMIT_PER_MINUTE = 5
RESET_CONFIRM_LIMIT_PER_MINUTE = 10
VERIFY_REQUEST_LIMIT_PER_MINUTE = 5
VERIFY_CONFIRM_LIMIT_PER_MINUTE = 10

# Canal de entrega do token de recuperacao: callback
# (email, token, expires_at) registrado pelo servidor quando um
# provedor aprovado existir. Padrao: nenhum (fail-closed).
_password_reset_delivery = None
_email_verification_delivery = None


def set_password_reset_delivery(callback) -> None:
    """Registra (ou limpa, com None) o canal de entrega do token."""
    global _password_reset_delivery
    _password_reset_delivery = callback


class RegisterBody(BaseModel):
    account: str
    email: str
    password: str
    # Cadastro completo (demonstracao): obrigatorio no cadastro
    # aberto; opcional no provisionamento legado por operador/chave.
    name: str | None = None
    company: str | None = None
    account_type: str | None = None
    password_confirmation: str | None = None
    terms_accepted: bool = False
    terms_version: str | None = None


class LoginBody(BaseModel):
    email: str
    password: str


class PasswordResetRequestBody(BaseModel):
    email: str


class PasswordResetConfirmBody(BaseModel):
    token: str
    new_password: str


class EmailVerificationRequestBody(BaseModel):
    email: str


class EmailVerificationConfirmBody(BaseModel):
    token: str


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
                        request: Request) -> bool:
    """True quando e cadastro aberto (exige cadastro completo)."""
    if _open_registration():
        return True
    user = session_user_from_request(request)
    if user is not None and user.get("account") == account:
        return False
    if account_api_keys():
        # So a chave da propria conta cadastra usuarios nela.
        require_account_key(account, presented_key)
        return False
    # Modo legado: cadastro e operacao do operador (chave execute).
    api_key = verify_api_key(presented_key=presented_key,
                             request=request)
    if api_key.scope != "execute":
        raise HTTPException(
            status_code=403,
            detail={"error": "FORBIDDEN",
                    "message": "Registration is not allowed."})
    return False


def _cookie_secure(request: Request) -> bool:
    raw = (os.environ.get("LLM_SESSION_COOKIE_SECURE") or "").strip()
    if raw == "1":
        return True
    if raw in ("", "0"):
        return request.url.scheme == "https"
    raise _unavailable()


def reset_login_attempts() -> None:
    """Limpa os contadores de login/recuperacao (testes)."""
    with _login_lock:
        _login_attempts.clear()
    with _reset_lock:
        _reset_attempts.clear()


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



def _check_reset_rate(request: Request, bucket: str, limit: int) -> None:
    client = request.client.host if request.client else "unknown"
    key = f"{bucket}\x00{client}"
    window = int(time.time() // 60)
    with _reset_lock:
        stored_window, count = _reset_attempts.get(key, (window, 0))
        if stored_window != window:
            stored_window, count = window, 0
        if count >= limit:
            raise HTTPException(
                status_code=429,
                detail={"error": "TOO_MANY_REQUESTS",
                        "message": "Too many attempts."},
                headers={"Retry-After": "60"})
        _reset_attempts[key] = (stored_window, count + 1)


def set_email_verification_delivery(callback) -> None:
    """Registra (ou limpa, com None) o canal de verificacao."""
    global _email_verification_delivery
    _email_verification_delivery = callback


def _verification_delivery_enabled() -> bool:
    raw = (os.environ.get(
        "LLM_EMAIL_VERIFICATION_DELIVERY_ENABLED") or "").strip()
    if raw in ("", "0"):
        return False
    if raw == "1":
        return True
    raise _unavailable()


def _reset_delivery_enabled() -> bool:
    raw = (os.environ.get(
        "LLM_PASSWORD_RESET_DELIVERY_ENABLED") or "").strip()
    if raw in ("", "0"):
        return False
    if raw == "1":
        return True
    raise _unavailable()

@router.post("/api/v1/auth/register", status_code=201)
def register(body: RegisterBody, request: Request,
             x_api_key: str | None = Header(default=None),
             store: UserAuthStore = Depends(get_user_auth_store)):
    open_registration = _guard_registration(
        body.account.strip(), x_api_key, request)
    profile = None
    if open_registration or body.name is not None or (
            body.account_type is not None):
        profile = {
            "name": body.name, "company": body.company,
            "account_type": body.account_type,
            "password_confirmation": body.password_confirmation,
            "terms_accepted": body.terms_accepted,
            "terms_version": body.terms_version,
        }
    try:
        user = store.register(
            body.account, body.email, body.password,
            profile=profile, require_profile=open_registration)
    except DemoLimitExceeded as exc:
        raise HTTPException(
            status_code=403,
            detail={"error": exc.code, "message": exc.message},
        ) from None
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
            "email": user["email"],
            "email_verified": user["email_verified"],
            "name": user.get("name", ""),
            "company": user.get("company", ""),
            "account_type": user.get("account_type", ""),
            "demo": user.get("demo")}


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
        "email_verified": result["email_verified"],
        "name": result.get("name", ""),
        "company": result.get("company", ""),
        "account_type": result.get("account_type", ""),
        "demo": result.get("demo"),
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
            "email": user["email"],
            "email_verified": bool(user.get("email_verified")),
            "name": user.get("name", ""),
            "company": user.get("company", ""),
            "account_type": user.get("account_type", ""),
            "demo": user.get("demo"),
            "expires_at": user["expires_at"]}


@router.get("/api/v1/auth/demo")
def demo_status(request: Request,
                store: UserAuthStore = Depends(get_user_auth_store)):
    """Uso restante da demonstracao da propria conta (sessao)."""
    user = session_user_from_request(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "AUTHENTICATION_REQUIRED",
                    "message": "A valid session is required."})
    try:
        status = store.demo_status(user["account"])
    except AuthStoreUnavailable:
        raise _unavailable() from None
    return {"demo": status}


ADMIN_COOKIE_NAME = "pa_admin_session"


def _admin_token(request: Request) -> str | None:
    return (request.headers.get("X-Admin-Token")
            or request.cookies.get(ADMIN_COOKIE_NAME))


def _require_admin(request: Request, store: UserAuthStore) -> dict:
    try:
        session = store.admin_session(_admin_token(request))
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if session is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "AUTHENTICATION_REQUIRED",
                    "message": "Acesso de dono/administrador "
                               "requer login proprio."})
    return session


@router.post("/api/v1/auth/admin/login")
def admin_login(body: LoginBody, request: Request,
                store: UserAuthStore = Depends(get_user_auth_store)):
    """Login do dono: provisionado so por configuracao do servidor."""
    _check_login_rate(request, "admin:" + (body.email or ""))
    try:
        result = store.admin_login(body.email, body.password)
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if result is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "AUTHENTICATION_REQUIRED",
                    "message": "Invalid email or password."})
    response = JSONResponse({
        "role": "admin", "expires_at": result["expires_at"]})
    response.set_cookie(
        ADMIN_COOKIE_NAME, result["token"],
        max_age=store.ADMIN_SESSION_TTL_SECONDS,
        httponly=True, samesite="lax",
        secure=_cookie_secure(request), path="/")
    return response


@router.get("/api/v1/auth/admin/me")
def admin_me(request: Request,
             store: UserAuthStore = Depends(get_user_auth_store)):
    return _require_admin(request, store)


@router.post("/api/v1/auth/admin/logout")
def admin_logout(request: Request,
                 store: UserAuthStore = Depends(get_user_auth_store)):
    _require_admin(request, store)
    try:
        revoked = store.admin_logout(_admin_token(request))
    except AuthStoreUnavailable:
        raise _unavailable() from None
    response = JSONResponse({"revoked": revoked})
    response.delete_cookie(
        ADMIN_COOKIE_NAME, path="/", httponly=True,
        samesite="lax", secure=_cookie_secure(request))
    return response


@router.get("/api/v1/auth/admin/tools")
def admin_tools(request: Request,
                store: UserAuthStore = Depends(get_user_auth_store)):
    """Ferramentas do dono: agregados, sem dado de cliente."""
    _require_admin(request, store)
    try:
        return store.admin_tools_status()
    except AuthStoreUnavailable:
        raise _unavailable() from None


@router.get("/api/v1/auth/admin/clients")
def admin_clients(request: Request, q: str = "", limit: int = 50,
                  offset: int = 0,
                  store: UserAuthStore = Depends(get_user_auth_store)):
    """Clientes cadastrados: somente dono, metadados minimos."""
    _require_admin(request, store)
    try:
        return store.admin_clients(q, limit, offset)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "VALIDATION_ERROR",
                    "message": str(exc)}) from exc
    except AuthStoreUnavailable:
        raise _unavailable() from None


@router.post("/api/v1/auth/password-reset/request", status_code=202)
def password_reset_request(
        body: PasswordResetRequestBody, request: Request,
        store: UserAuthStore = Depends(get_user_auth_store)):
    # Limite por (IP, e-mail) sem revelar existencia da conta.
    email = (body.email or "").strip().lower()
    _check_reset_rate(
        request, f"request\x00{email}",
        RESET_REQUEST_LIMIT_PER_MINUTE)
    generic = {
        "message": "If an account exists for this email, "
                   "password reset instructions were sent."}
    try:
        enabled = _reset_delivery_enabled()
    except HTTPException:
        raise
    if not enabled or _password_reset_delivery is None:
        # Fail-closed: sem canal aprovado, nenhum token e emitido
        # e a resposta e a mesma generica.
        return generic
    try:
        issued = store.request_password_reset(email)
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if issued is not None:
        try:
            _password_reset_delivery(
                issued["email"], issued["token"],
                issued["expires_at"])
        except Exception:
            # Falha de entrega invalida o token; nada do token ou
            # do e-mail vai para log/resposta.
            try:
                store.cancel_password_reset(issued["token"])
            except AuthStoreUnavailable:
                pass
    return generic


@router.post("/api/v1/auth/password-reset/confirm")
def password_reset_confirm(
        body: PasswordResetConfirmBody, request: Request,
        store: UserAuthStore = Depends(get_user_auth_store)):
    _check_reset_rate(
        request, "confirm", RESET_CONFIRM_LIMIT_PER_MINUTE)
    try:
        done = store.reset_password(body.token, body.new_password)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "VALIDATION_ERROR", "message": str(exc)},
        ) from exc
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if not done:
        # Generico: expirado, usado e invalido sao iguais.
        raise HTTPException(
            status_code=400,
            detail={"error": "INVALID_TOKEN",
                    "message": "The reset token is invalid or "
                               "has expired."})
    response = JSONResponse({"password_reset": True})
    response.delete_cookie(
        SESSION_COOKIE_NAME, path="/", httponly=True,
        samesite="lax", secure=_cookie_secure(request))
    return response


@router.post("/api/v1/auth/email-verification/request",
             status_code=202)
def email_verification_request(
        body: EmailVerificationRequestBody, request: Request,
        store: UserAuthStore = Depends(get_user_auth_store)):
    # Generico exista ou nao o e-mail, ja verificado ou nao.
    email = (body.email or "").strip().lower()
    _check_reset_rate(
        request, f"verify-request\x00{email}",
        VERIFY_REQUEST_LIMIT_PER_MINUTE)
    generic = {
        "message": "If verification is required for this email, "
                   "verification instructions were sent."}
    if not _verification_delivery_enabled() or (
            _email_verification_delivery is None):
        # Fail-closed: sem canal aprovado, nenhum token e emitido.
        return generic
    try:
        issued = store.request_email_verification(email)
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if issued is not None:
        try:
            _email_verification_delivery(
                issued["email"], issued["token"],
                issued["expires_at"])
        except Exception:
            try:
                store.cancel_email_verification(issued["token"])
            except AuthStoreUnavailable:
                pass
    return generic


@router.post("/api/v1/auth/email-verification/confirm")
def email_verification_confirm(
        body: EmailVerificationConfirmBody, request: Request,
        store: UserAuthStore = Depends(get_user_auth_store)):
    _check_reset_rate(
        request, "verify-confirm",
        VERIFY_CONFIRM_LIMIT_PER_MINUTE)
    try:
        done = store.verify_email(body.token)
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if not done:
        # Generico: expirado, usado e invalido sao iguais.
        raise HTTPException(
            status_code=400,
            detail={"error": "INVALID_TOKEN",
                    "message": "The verification token is invalid "
                               "or has expired."})
    return {"email_verified": True}
