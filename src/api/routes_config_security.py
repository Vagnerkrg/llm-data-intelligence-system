"""Config-security API (issue #95). Reads: read key; mutations: execute.
No route accepts or returns a secret value; scan returns rule+line only."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_config_security_platform
from src.api.rate_limit import check_rate_limit
from src.config_security.platform import ConfigSecurityPlatform
from src.config_security.reports import summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None
    text: str | None = None


@router.get("/api/v1/config-security/summary", dependencies=_READ)
def summary(platform: ConfigSecurityPlatform = Depends(
        get_config_security_platform)):
    return summary_report(platform)


@router.post("/api/v1/config-security/declarations", dependencies=_WRITE)
def declare(body: Payload, platform: ConfigSecurityPlatform = Depends(
        get_config_security_platform)):
    record = platform.declare(body.payload or {})
    return {"items_declared": len(record["items"]),
            "gate": platform.gate()["status"]}


@router.post("/api/v1/config-security/scan", dependencies=_WRITE)
def scan(body: Payload, platform: ConfigSecurityPlatform = Depends(
        get_config_security_platform)):
    return platform.scan(body.text or "")
