"""Compose-local API (issue #122). Integration pending: register
router in app.py and add get_compose_local_platform to dependencies.py.
Validation of declared specs only; Docker is never executed."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_compose_local_platform
from src.api.rate_limit import check_rate_limit
from src.compose_local.platform import ComposeLocalPlatform
from src.compose_local.reports import build_report
router=APIRouter()
_READ=[Depends(verify_api_key),Depends(check_rate_limit)]
_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]
class Payload(BaseModel):
    payload: dict | None = None
@router.get("/api/v1/compose-local/dashboard",dependencies=_READ)
def dashboard(platform:ComposeLocalPlatform=Depends(get_compose_local_platform)):
    return platform.dashboard()
@router.get("/api/v1/compose-local/report/{kind}",dependencies=_READ)
def report(kind:str,platform:ComposeLocalPlatform=Depends(get_compose_local_platform)):
    return build_report(kind,platform)
@router.post("/api/v1/compose-local/validate",dependencies=_WRITE)
def validate(body:Payload,platform:ComposeLocalPlatform=Depends(get_compose_local_platform)):
    return platform.validate(body.payload or {})
