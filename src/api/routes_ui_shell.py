"""UI Application Shell API (issue #102). Reads: read key; mutations:
execute. Router registered in app.py; platform provided by
get_ui_shell_platform in src/api/dependencies.py. The gate only records
declared shell coverage; it never serves credentials."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_shell_platform
from src.api.rate_limit import check_rate_limit
from src.ui_shell.platform import UiShellPlatform
from src.ui_shell.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-shell/summary", dependencies=_READ)
def summary(platform: UiShellPlatform = Depends(get_ui_shell_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-shell/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-shell/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: UiShellPlatform = Depends(get_ui_shell_platform)):
    return {"gate": platform.declare(body.payload or {})}
