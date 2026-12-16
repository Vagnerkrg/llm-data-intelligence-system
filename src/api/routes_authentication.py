"""Authentication baseline API (issue #92). Reads: read key; mutations:
execute. Router registered in app.py; platform via dependencies.py.
No route accepts credential values or authenticates anyone; the runtime
API-key dependency remains the enforcement point."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_authentication_platform
from src.api.rate_limit import check_rate_limit
from src.authentication.platform import AuthenticationBaselinePlatform
from src.authentication.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/authentication/dashboard", dependencies=_READ)
def dashboard(platform: AuthenticationBaselinePlatform = Depends(
        get_authentication_platform)):
    return platform.dashboard()


@router.get("/api/v1/authentication/evaluate", dependencies=_READ)
def evaluate(platform: AuthenticationBaselinePlatform = Depends(
        get_authentication_platform)):
    return platform.evaluate()


@router.post("/api/v1/authentication/methods", dependencies=_WRITE)
def declare_method(body: Payload, platform: AuthenticationBaselinePlatform
                   = Depends(get_authentication_platform)):
    return platform.declare_method(body.payload or {})


@router.post("/api/v1/authentication/endpoints", dependencies=_WRITE)
def declare_endpoint(body: Payload, platform: AuthenticationBaselinePlatform
                     = Depends(get_authentication_platform)):
    return platform.declare_endpoint(body.payload or {})


@router.post("/api/v1/authentication/capabilities", dependencies=_WRITE)
def declare_capability(body: Payload, platform: AuthenticationBaselinePlatform
                       = Depends(get_authentication_platform)):
    return platform.declare_capability(body.payload or {})


@router.get("/api/v1/authentication/report/{kind}", dependencies=_READ)
def report(kind: str, platform: AuthenticationBaselinePlatform = Depends(
        get_authentication_platform)):
    return build_report(kind, platform)
