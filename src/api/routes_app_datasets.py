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
)
from src.app_datasets.store import MAX_UPLOAD_BYTES, AppDatasetStore
from src.client_learning.store import ClientLearningStore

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
            get_client_learning_store)):
    user = _user(request)
    raw = await request.body()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise _invalid("arquivo acima do limite de 5 MB")
    try:
        summary = store.ingest(
            user["account"], context, x_filename or "", raw)
    except ValueError as exc:
        raise _invalid(str(exc)) from exc
    learned = False
    if learn == 1:
        # Opt-in explicito da tela: perfil (sem linhas brutas) entra
        # no aprendizado isolado desta conta/contexto.
        from src.app_datasets.store import parse_upload
        rows = parse_upload(x_filename or "", raw)
        learning.set_consent(user["account"], context, True)
        result = learning.ingest_spreadsheet(
            user["account"], context, summary["source"], rows)
        learned = bool(result.get("learned"))
    return {**summary, "context": context, "learned": learned}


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
    return {"deleted": True}


@router.post("/api/v1/app/ask")
def app_ask(
        body: AppAskBody, request: Request,
        store: AppDatasetStore = Depends(get_app_dataset_store),
        learning: ClientLearningStore = Depends(
            get_client_learning_store)):
    user = _user(request)
    try:
        result = store.ask(user["account"], body.context,
                           body.question, body.dataset_id)
    except ValueError as exc:
        raise _invalid(str(exc)) from exc
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND",
                    "message": "Envie uma planilha antes de perguntar."})
    try:
        learning.record_question(
            user["account"], body.context, body.question)
    except ValueError:
        pass
    return result
