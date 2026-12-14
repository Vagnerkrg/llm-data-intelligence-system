"""Secrets management API (issue #121). Reads: read key; mutations:
execute. Integration pending: register router in app.py and add
get_secrets_platform to src/api/dependencies.py. References only --
no endpoint accepts or returns a secret value."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_secrets_platform
from src.api.rate_limit import check_rate_limit
from src.secrets_management.platform import SecretsPlatform
from src.secrets_management.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/secrets/dashboard", dependencies=_READ)
def dashboard(platform: SecretsPlatform = Depends(get_secrets_platform)):
    return platform.dashboard()

@router.get("/api/v1/secrets/alerts", dependencies=_READ)
def alerts(platform: SecretsPlatform = Depends(get_secrets_platform)):
    return platform.alerts()

@router.get("/api/v1/secrets/report/{kind}", dependencies=_READ)
def report(kind: str,
           platform: SecretsPlatform = Depends(get_secrets_platform)):
    return build_report(kind, platform)

@router.post("/api/v1/secrets/references", dependencies=_WRITE)
def declare_reference(body: Payload,
                      platform: SecretsPlatform
                      = Depends(get_secrets_platform)):
    return platform.declare_reference(body.payload or {})

@router.post("/api/v1/secrets/expected", dependencies=_WRITE)
def declare_expected(body: Payload,
                     platform: SecretsPlatform
                     = Depends(get_secrets_platform)):
    return platform.declare_expected(body.payload or {})

@router.post("/api/v1/secrets/rotation-plan", dependencies=_WRITE)
def rotation_plan(body: Payload,
                  platform: SecretsPlatform
                  = Depends(get_secrets_platform)):
    return platform.rotation_plan(body.payload or {})
