"""Aprendizado isolado por cliente -- API (gaps #346).

Leituras aceitam a chave read-only; mutacoes exigem escopo execute.
Toda rota exige X-Account-Id igual a conta da rota: cruzamento entre
contas falha fechado (403) mesmo com chave valida. Isso evita acesso
acidental a base de outro cliente; com LLM_ACCOUNT_API_KEYS
configurado, cada conta exige a propria chave.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from src.api.auth import (
    require_account_key_or_session,
    require_execute_scope_or_session,
    verify_api_key_or_session,
)
from src.api.dependencies import get_client_learning_store
from src.api.rate_limit import check_rate_limit_or_session
from src.client_learning.store import ClientLearningStore

router = APIRouter()
_READ = [Depends(verify_api_key_or_session),
         Depends(check_rate_limit_or_session)]
_WRITE = [Depends(require_execute_scope_or_session),
          Depends(check_rate_limit_or_session)]


def _guard(account: str, header_account: str | None,
           presented_key: str | None = None,
           request: Request | None = None) -> None:
    if not header_account or header_account != account:
        raise HTTPException(
            status_code=403,
            detail={"error": "FORBIDDEN",
                    "message": "Account header does not match route."},
        )
    # Gaps #346: com chaves por conta configuradas, so a chave da
    # propria conta acessa a base isolada (global nao cruza contas).
    require_account_key_or_session(account, presented_key, request)


def _call(fn):
    try:
        return fn()
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "VALIDATION_ERROR", "message": str(exc)},
        ) from exc


class ConsentBody(BaseModel):
    enabled: bool
    erase: bool = False


class SpreadsheetBody(BaseModel):
    source: str
    rows: list[dict] = []
    category_map: dict | None = None


class TeachBody(BaseModel):
    kind: str
    key: str
    value: str


class QuestionBody(BaseModel):
    question: str


@router.post(
    "/api/v1/client-learning/{account}/{context}/consent",
    dependencies=_WRITE)
def consent(account: str, context: str, body: ConsentBody, request: Request,
            x_account_id: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None),
            store: ClientLearningStore = Depends(
                get_client_learning_store)):
    _guard(account, x_account_id, x_api_key, request)
    return _call(lambda: store.set_consent(
        account, context, body.enabled, erase=body.erase))


@router.post(
    "/api/v1/client-learning/{account}/{context}/spreadsheets",
    dependencies=_WRITE)
def ingest(account: str, context: str, body: SpreadsheetBody, request: Request,
           x_account_id: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None),
           store: ClientLearningStore = Depends(
               get_client_learning_store)):
    _guard(account, x_account_id, x_api_key, request)
    return _call(lambda: store.ingest_spreadsheet(
        account, context, body.source, body.rows,
        category_map=body.category_map))


@router.post(
    "/api/v1/client-learning/{account}/{context}/teach",
    dependencies=_WRITE)
def teach(account: str, context: str, body: TeachBody, request: Request,
          x_account_id: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None),
          store: ClientLearningStore = Depends(
              get_client_learning_store)):
    _guard(account, x_account_id, x_api_key, request)
    return _call(lambda: store.teach(
        account, context, body.kind, body.key, body.value))


@router.post(
    "/api/v1/client-learning/{account}/{context}/questions",
    dependencies=_WRITE)
def question(account: str, context: str, body: QuestionBody, request: Request,
             x_account_id: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None),
             store: ClientLearningStore = Depends(
                 get_client_learning_store)):
    _guard(account, x_account_id, x_api_key, request)
    return _call(lambda: store.record_question(
        account, context, body.question))


@router.get(
    "/api/v1/client-learning/{account}/{context}/profile",
    dependencies=_READ)
def profile(account: str, context: str, request: Request,
            x_account_id: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None),
            store: ClientLearningStore = Depends(
                get_client_learning_store)):
    _guard(account, x_account_id, x_api_key, request)
    return _call(lambda: store.profile(account, context))


@router.get(
    "/api/v1/client-learning/{account}/{context}/resolve",
    dependencies=_READ)
def resolve(account: str, context: str, term: str, request: Request,
            x_account_id: str | None = Header(default=None),
            x_api_key: str | None = Header(default=None),
            store: ClientLearningStore = Depends(
                get_client_learning_store)):
    _guard(account, x_account_id, x_api_key, request)
    return _call(lambda: store.resolve(account, context, term))
