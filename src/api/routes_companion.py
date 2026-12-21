"""Rotas de pareamento QR do app companheiro (gaps #346 / #260).

- Gerar convite, aprovar, recusar, listar e revogar exigem sessao
  valida; a conta vem da sessao, nunca de cabecalho declarado, e
  uma conta nao alcanca convites/aparelhos de outra (erro generico).
- O QR contem apenas token temporario de uso unico + id opaco de
  pareamento: nunca senha, chave, IP/porta, caminho ou dado.
- O aparelho gera a propria sessao e envia so o hash (SHA-256) no
  claim; o token fica na memoria do aparelho e viaja apenas no
  header X-Companion-Token. No servidor, somente hashes.
- Claim invalido/expirado/usado responde o mesmo erro generico.
- Pergunta do acompanhante e somente leitura sobre a base isolada
  da propria conta/contexto, sempre com fontes.
"""
from __future__ import annotations

import re
import threading
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from src.api.auth import session_user_from_request
from src.api.dependencies import (
    get_app_dataset_store,
    get_companion_store,
    get_user_auth_store,
)
from src.app_datasets.store import AppDatasetStore
from src.answer_history.policy import answer_history_status
from src.companion.pairing import COMPANION_LABEL
from src.companion.store import CompanionStore, CompanionStoreUnavailable
from src.user_auth.store import (
    DEMO_DEVICE_LIMIT,
    AuthStoreUnavailable,
    DemoLimitExceeded,
    UserAuthStore,
)

router = APIRouter()

# Limites basicos (instancia unica, janela fixa de 1 minuto).
_lock = threading.Lock()
_attempts: dict[str, tuple[int, int]] = {}
INVITE_LIMIT_PER_MINUTE = 10
CLAIM_LIMIT_PER_MINUTE = 10
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def _rate_limit(key: str, limit: int) -> None:
    now = int(time.time()) // 60
    with _lock:
        window, count = _attempts.get(key, (now, 0))
        if window != now:
            window, count = now, 0
        count += 1
        _attempts[key] = (window, count)
    if count > limit:
        raise HTTPException(
            status_code=429,
            detail={"error": "RATE_LIMITED",
                    "message": "Too many attempts. Try again later."})


def reset_companion_attempts() -> None:
    """Limpa os contadores (testes)."""
    with _lock:
        _attempts.clear()


def _user(request: Request) -> dict:
    user = session_user_from_request(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "AUTHENTICATION_REQUIRED",
                    "message": "A valid session is required."})
    return user


def _generic(status: int = 401) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error": "PAIRING_INVALID",
                "message": "Convite invalido, expirado ou ja utilizado."})


def _demo_device_guard(account: str, auth: UserAuthStore,
                       store: CompanionStore) -> None:
    """Demonstracao: 1 celular pareado. Legado: sem novo limite."""
    try:
        status = auth.demo_status(account)
        auth.check_demo(account, "device")
    except DemoLimitExceeded as exc:
        raise HTTPException(
            status_code=403,
            detail={"error": exc.code, "message": exc.message}) from None
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if status is None:
        return
    active = [d for d in store.list_devices(account)
              if not d.get("revoked")]
    if len(active) >= DEMO_DEVICE_LIMIT:
        raise HTTPException(
            status_code=403,
            detail={"error": "DEMO_DEVICE_LIMIT",
                    "message": "A demonstracao permite 1 celular "
                               "pareado (1 de 1 usado). Revogue o "
                               "atual para trocar ou assine o plano "
                               "Empresa/adicional de acesso para "
                               "mais aparelhos."})


def _unavailable() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={"error": "SERVICE_UNAVAILABLE",
                "message": "Companion pairing is unavailable."})


def _device(request: Request, store: CompanionStore) -> dict:
    token = request.headers.get("X-Companion-Token")
    device = store.authenticate(token) if token else None
    if device is None:
        raise _generic()
    return device


class InviteBody(BaseModel):
    context: str = "personal"


class ClaimBody(BaseModel):
    pairing_id: str
    credential: str
    device_name: str = "Celular"
    session_hash: str


class CompanionAskBody(BaseModel):
    question: str
    context: str = "personal"


@router.post("/api/v1/companion/invites", status_code=201)
def create_invite(
        body: InviteBody, request: Request,
        store: CompanionStore = Depends(get_companion_store),
        auth: UserAuthStore = Depends(get_user_auth_store)):
    user = _user(request)
    _rate_limit(f"invite:{user['account']}", INVITE_LIMIT_PER_MINUTE)
    _demo_device_guard(user["account"], auth, store)
    try:
        return store.create_invite(user["account"], body.context)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "VALIDATION_ERROR",
                    "message": str(exc)}) from exc
    except CompanionStoreUnavailable as exc:
        raise _unavailable() from exc


@router.post("/api/v1/companion/claim")
def claim(body: ClaimBody, request: Request,
          store: CompanionStore = Depends(get_companion_store)):
    client = request.client.host if request.client else "unknown"
    _rate_limit(f"claim:{client}", CLAIM_LIMIT_PER_MINUTE)
    if not _HASH_RE.fullmatch(body.session_hash or ""):
        raise _generic()
    try:
        return store.claim(body.pairing_id, body.credential,
                           body.device_name[:80], body.session_hash)
    except PermissionError as exc:
        raise _generic() from exc
    except CompanionStoreUnavailable as exc:
        raise _unavailable() from exc


@router.get("/api/v1/companion/pending")
def list_pending(request: Request,
                 store: CompanionStore = Depends(get_companion_store)):
    user = _user(request)
    return {"pending": store.list_pending(user["account"])}


@router.post("/api/v1/companion/invites/{pairing_id}/approve")
def approve(pairing_id: str, request: Request,
            store: CompanionStore = Depends(get_companion_store),
            auth: UserAuthStore = Depends(get_user_auth_store)):
    user = _user(request)
    _demo_device_guard(user["account"], auth, store)
    try:
        result = store.approve(pairing_id, user["account"])
    except PermissionError as exc:
        raise _generic(404) from exc
    # A sessao e do aparelho (hash no claim); nenhum token devolvido.
    return {"device_id": result["device_id"], "role": result["role"],
            "context": result["context"], "label": COMPANION_LABEL}


@router.post("/api/v1/companion/invites/{pairing_id}/reject")
def reject(pairing_id: str, request: Request,
           store: CompanionStore = Depends(get_companion_store)):
    user = _user(request)
    if not store.reject(pairing_id, user["account"]):
        raise _generic(404)
    return {"rejected": True}


@router.get("/api/v1/companion/devices")
def list_devices(request: Request,
                 store: CompanionStore = Depends(get_companion_store)):
    user = _user(request)
    return {"devices": store.list_devices(user["account"])}


@router.delete("/api/v1/companion/devices/{device_id}")
def revoke(device_id: str, request: Request,
           store: CompanionStore = Depends(get_companion_store)):
    user = _user(request)
    if not store.revoke(device_id, user["account"]):
        raise _generic(404)
    return {"revoked": True}


@router.get("/api/v1/companion/status")
def status(request: Request,
           store: CompanionStore = Depends(get_companion_store)):
    token = request.headers.get("X-Companion-Token")
    if not token:
        raise _generic()
    device = store.authenticate(token)
    if device is not None:
        return {"state": "online", "label": COMPANION_LABEL,
                "can_ask": True, "role": device["role"],
                "context": device["context"]}
    pending = store.pending_state(token)
    if pending is not None:
        return pending
    raise _generic()


@router.post("/api/v1/companion/ask")
def companion_ask(
        body: CompanionAskBody, request: Request,
        store: CompanionStore = Depends(get_companion_store),
        datasets: AppDatasetStore = Depends(get_app_dataset_store),
        auth: UserAuthStore = Depends(get_user_auth_store)):
    device = _device(request, store)
    try:
        auth.check_demo(device["owner_id"], "question")
    except DemoLimitExceeded as exc:
        raise HTTPException(
            status_code=403,
            detail={"error": exc.code, "message": exc.message}) from None
    except AuthStoreUnavailable:
        raise _unavailable() from None
    if body.context != device["context"]:
        raise _generic(403)
    try:
        result = datasets.ask(device["owner_id"], body.context,
                              body.question, None)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "VALIDATION_ERROR",
                    "message": str(exc)}) from exc
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND",
                    "message": "Envie uma planilha antes de perguntar."})
    result["answer_history"] = answer_history_status()
    try:
        result["demo"] = auth.consume_question(device["owner_id"])
    except DemoLimitExceeded as exc:
        raise HTTPException(
            status_code=403,
            detail={"error": exc.code, "message": exc.message}) from None
    except AuthStoreUnavailable:
        raise _unavailable() from None
    return result
