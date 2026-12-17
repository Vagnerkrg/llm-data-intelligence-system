"""Query Interface gate API (issue #105). Reads: read key;
mutations: execute. The gate only records declared UI coverage; it
never accepts or runs queries (POST /ask remains the only query
entry point)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_query_platform
from src.api.rate_limit import check_rate_limit
from src.ui_query.platform import UiQueryPlatform
from src.ui_query.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-query/summary", dependencies=_READ)
def summary(
        platform: UiQueryPlatform = Depends(get_ui_query_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-query/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-query/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: UiQueryPlatform = Depends(get_ui_query_platform)):
    return {"gate": platform.declare(body.payload or {})}
