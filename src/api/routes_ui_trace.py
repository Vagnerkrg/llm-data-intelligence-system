"""Cognitive Trace Visualization gate API (issue #107).

Reads: read key; mutations: execute. Integration pending: register
router in app.py and add get_ui_trace_platform to
src/api/dependencies.py. The gate only records declared UI
coverage; trace data itself remains served by the existing
execution trace endpoint.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_trace_platform
from src.api.rate_limit import check_rate_limit
from src.ui_trace.platform import UiTracePlatform
from src.ui_trace.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-trace/summary", dependencies=_READ)
def summary(
        platform: UiTracePlatform = Depends(
            get_ui_trace_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-trace/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-trace/declarations",
             dependencies=_WRITE)
def declare(body: Payload,
            platform: UiTracePlatform = Depends(
                get_ui_trace_platform)):
    return {"gate": platform.declare(body.payload or {})}
