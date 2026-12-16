"""Data-protection API (issue #96). Reads: read key; mutations: execute.
Protect returns only the redacted view; no secret value is echoed."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_data_protection_platform
from src.api.rate_limit import check_rate_limit
from src.data_protection.platform import DataProtectionPlatform
from src.data_protection.reports import summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/data-protection/summary", dependencies=_READ)
def summary(platform: DataProtectionPlatform = Depends(
        get_data_protection_platform)):
    return summary_report(platform)


@router.post("/api/v1/data-protection/declarations", dependencies=_WRITE)
def declare(body: Payload, platform: DataProtectionPlatform = Depends(
        get_data_protection_platform)):
    record = platform.declare(body.payload or {})
    return {"items_declared": len(record["items"]),
            "gate": platform.gate()["status"]}


@router.post("/api/v1/data-protection/protect", dependencies=_WRITE)
def protect(body: Payload, platform: DataProtectionPlatform = Depends(
        get_data_protection_platform)):
    return platform.protect(body.payload or {})
