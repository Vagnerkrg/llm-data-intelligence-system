"""Execution Dashboard gate API (issue #106).

Reads: read key; mutations: execute. Integration pending: register
router in app.py and add get_ui_execution_platform to
src/api/dependencies.py. The gate only records declared UI
coverage; execution data itself remains served by the existing
execution/cognitive-state endpoints.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_execution_platform
from src.api.rate_limit import check_rate_limit
from src.ui_execution.platform import UiExecutionPlatform
from src.ui_execution.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-execution/summary", dependencies=_READ)
def summary(
        platform: UiExecutionPlatform = Depends(
            get_ui_execution_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-execution/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-execution/declarations",
             dependencies=_WRITE)
def declare(body: Payload,
            platform: UiExecutionPlatform = Depends(
                get_ui_execution_platform)):
    return {"gate": platform.declare(body.payload or {})}
