"""UI documentation API (issue #113). Reads: read key; mutations:
execute. Router registered
in app.py; get_ui_docs_platform lives in src/api/dependencies.py. The gate only records
declared documentation coverage; it never reads the repo."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_docs_platform
from src.api.rate_limit import check_rate_limit
from src.ui_docs.platform import UiDocsPlatform
from src.ui_docs.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-docs/summary", dependencies=_READ)
def summary(platform: UiDocsPlatform = Depends(get_ui_docs_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-docs/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-docs/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: UiDocsPlatform = Depends(get_ui_docs_platform)):
    return {"gate": platform.declare(body.payload or {})}
