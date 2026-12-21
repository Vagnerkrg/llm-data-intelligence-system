"""Fluxo do app: upload isolado e pergunta com fontes (#346).

Somente sessao valida acessa; a conta vem da sessao, nunca de
cabecalho declarado, portanto uma conta nao alcanca a base de outra
por estas rotas. Upload e o corpo binario do arquivo (sem
dependencia de multipart), com nome em X-Filename e contexto em
query (personal|corporate). Consentimento de aprendizado e opt-in
explicito (learn=1): so entao o perfil entra no aprendizado isolado.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from src.api.auth import session_user_from_request
from src.api.dependencies import (
    get_app_dataset_store,
    get_client_learning_store,
    get_user_auth_store,
)
from src.app_datasets.store import (
    MAX_UPLOAD_BYTES,
    AppDatasetStore,
    parse_upload,
)
from src.answer_history.policy import answer_history_status
from src.client_learning.store import ClientLearningStore
from src.user_auth.store import (
    AuthStoreUnavailable,
    DemoLimitExceeded,
    UserAuthStore,
)

router = APIRouter()


def _user(request: Request) -> dict:
    user = session_user_from_request(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={"error": "AUTHENTICATION_REQUIRED",
                    "message": "A valid session is required."})
    return user


def _invalid(message: str) -> HTTPException:
    return HTTPException(
        status_code=422,
        detail={"error": "VALIDATION_ERROR", "message": message})


def _demo_error(exc: DemoLimitExceeded) -> HTTPException:
    return HTTPException(
        status_code=403,
        detail={"error": exc.code, "message": exc.message})


def _unavailable() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={"error": "SERVICE_UNAVAILABLE",
                "message": "Service unavailable."})


class AppAskBody(BaseModel):
    question: str
    context: str = "personal"
    dataset_id: str | None = None


@router.post("/api/v1/app/datasets", status_code=201)
async def upload_dataset(
        request: Request, context: str = "personal", learn: int = 0,
        x_filename: str | None = Header(default=None),
        store: AppDatasetStore = Depends(get_app_dataset_store),
        learning: ClientLearningStore = Depends(
            get_client_learning_store),
        auth: UserAuthStore = Depends(get_user_auth_store)):
    user = _user(request)
    # Leitura em partes com teto: corpo acima de 30 MB e recusado
    # sem acumular arquivo ilimitado na memoria do servidor.
    chunks, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise _invalid(
                "arquivo acima do limite de 30 MB da demonstracao; "
                "reduza o arquivo ou assine um plano pago")
        chunks.append(chunk)
    raw = b"".join(chunks)
    try:
        # Valida tipo/conteudo/limites antes de consumir credito:
        # upload recusado nao consome a demonstracao.
        parse_upload(x_filename or "", raw)
        auth.check_demo(user["account"], "upload")
    except DemoLimitExceeded as exc:
        raise _demo_error(exc) from None
    except AuthStoreUnavailable:
        raise _unavailable() from None
    except ValueError as exc:
        raise _invalid(str(exc)) from exc
    try:
        demo = auth.reserve_upload(user["account"])
    except DemoLimitExceeded as exc:
        raise _demo_error(exc) from None
    except AuthStoreUnavailable:
        raise _unavailable() from None
    try:
        summary = store.ingest(
            user["account"], context, x_filename or "", raw)
    except ValueError as exc:
        auth.release_upload(user["account"])
        raise _invalid(str(exc)) from exc
    learned = False
    if learn == 1:
        # Opt-in explicito da tela: perfil (sem linhas brutas) entra
        # no aprendizado isolado desta conta/contexto.
        rows = parse_upload(x_filename or "", raw)
        learning.set_consent(user["account"], context, True)
        result = learning.ingest_spreadsheet(
            user["account"], context, summary["source"], rows)
        learned = bool(result.get("learned"))
    return {**summary, "context": context, "learned": learned,
            "demo": demo}


@router.get("/api/v1/app/datasets")
def list_datasets(
        request: Request, context: str = "personal",
        store: AppDatasetStore = Depends(get_app_dataset_store)):
    user = _user(request)
    try:
        return {"datasets": store.list_datasets(user["account"], context)}
    except ValueError as exc:
        raise _invalid(str(exc)) from exc


@router.delete("/api/v1/app/datasets/{dataset_id}")
def delete_dataset(
        dataset_id: str, request: Request, context: str = "personal",
        store: AppDatasetStore = Depends(get_app_dataset_store)):
    user = _user(request)
    try:
        deleted = store.delete(user["account"], context, dataset_id)
    except ValueError as exc:
        raise _invalid(str(exc)) from exc
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND",
                    "message": "Dataset not found."})
    # Excluir nao devolve credito de upload da demonstracao
    # (devolver permitiria abuso por exclusao/reenvio).
    return {"deleted": True}


@router.post("/api/v1/app/ask")
def app_ask(
        body: AppAskBody, request: Request,
        store: AppDatasetStore = Depends(get_app_dataset_store),
        learning: ClientLearningStore = Depends(
            get_client_learning_store),
        auth: UserAuthStore = Depends(get_user_auth_store)):
    user = _user(request)
    try:
        auth.check_demo(user["account"], "question")
    except DemoLimitExceeded as exc:
        raise _demo_error(exc) from None
    except AuthStoreUnavailable:
        raise _unavailable() from None
    try:
        result = store.ask(user["account"], body.context,
                           body.question, body.dataset_id)
    except ValueError as exc:
        raise _invalid(str(exc)) from exc
    if result is None:
        # Sem base: pergunta recusada nao consome credito.
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND",
                    "message": "Envie uma planilha antes de perguntar."})
    result["answer_history"] = answer_history_status()
    try:
        result["demo"] = auth.consume_question(user["account"])
    except DemoLimitExceeded as exc:
        raise _demo_error(exc) from None
    except AuthStoreUnavailable:
        raise _unavailable() from None
    try:
        learning.record_question(
            user["account"], body.context, body.question)
    except ValueError:
        pass
    return result
