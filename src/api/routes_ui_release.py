"""UI Release Readiness gate API (issue #118). Reads: read key;
mutations: execute. The
gate only records declared hardening evidence and classified
findings; it never receives frontend payloads or secret values."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ui_release_platform
from src.api.rate_limit import check_rate_limit
from src.ui_release.platform import UiReleasePlatform
from src.ui_release.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/ui-release/summary", dependencies=_READ)
def summary(platform: UiReleasePlatform = Depends(
        get_ui_release_platform)):
    return summary_report(platform)


@router.get("/api/v1/ui-release/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/ui-release/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: UiReleasePlatform = Depends(
                get_ui_release_platform)):
    return {"gate": platform.declare(body.payload or {})}
