"""UI architecture API (issue #101). Reads: read key; mutations:
execute. Router registered in app.py; platform provided by
src/api/dependencies.py. The gate only
records declared blueprint coverage; it never serves credentials."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_architecture_platform
from src.api.rate_limit import check_rate_limit
from src.ui_architecture.platform import UiArchitecturePlatform
from src.ui_architecture.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-architecture/summary", dependencies=_READ)
def summary(platform: UiArchitecturePlatform = Depends(
        get_ui_architecture_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-architecture/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-architecture/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: UiArchitecturePlatform = Depends(
                get_ui_architecture_platform)):
    return {"gate": platform.declare(body.payload or {})}
