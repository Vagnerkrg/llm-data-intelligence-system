"""Authentication & Authorization UI gate API (issue #104). Reads:
read key; mutations: execute. Integration pending: register router in
app.py and add get_ui_auth_platform to src/api/dependencies.py. The
gate only records declared UI coverage; it never serves credentials
and is not a login/session endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_auth_platform
from src.api.rate_limit import check_rate_limit
from src.ui_auth.platform import UiAuthPlatform
from src.ui_auth.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-auth/summary", dependencies=_READ)
def summary(
        platform: UiAuthPlatform = Depends(get_ui_auth_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-auth/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-auth/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: UiAuthPlatform = Depends(get_ui_auth_platform)):
    return {"gate": platform.declare(body.payload or {})}
