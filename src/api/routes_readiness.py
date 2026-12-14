"""Readiness API routes (V1.32 #163).

Read endpoints accept the read-only key; recording evidence and
waivers requires the ``execute`` scope. The gate never deploys
anything: it only reports whether evidence supports "ready".
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_readiness_platform
from src.api.rate_limit import check_rate_limit
from src.readiness.platform import ReadinessPlatform
from src.readiness.reports import REPORT_NAMES

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class EvidenceRequest(BaseModel):
    check_id: str
    status: str
    environment: str = "development"
    source: str = ""
    detail: str = ""
    timestamp: str = ""


class WaiverRequest(BaseModel):
    check_id: str
    reason: str
    owner: str
    expires_at: str
    approved: bool = False
    environment: str = "production"


@router.get("/api/v1/readiness/evaluate", dependencies=_READ)
def evaluate(environment: str = "production",
             platform: ReadinessPlatform = Depends(get_readiness_platform)):
    return platform.evaluate(environment)


@router.get("/api/v1/readiness/gate", dependencies=_READ)
def gate(environment: str = "production",
         platform: ReadinessPlatform = Depends(get_readiness_platform)):
    return platform.gate(environment)


@router.get("/api/v1/readiness/reports/{name}", dependencies=_READ)
def report(name: str, environment: str = "production",
           platform: ReadinessPlatform = Depends(get_readiness_platform)):
    if name not in REPORT_NAMES:
        return {"error": "unknown report", "available": list(REPORT_NAMES)}
    return platform.report(name, environment)


@router.post("/api/v1/readiness/evidence", dependencies=_WRITE)
def record_evidence(body: EvidenceRequest,
                    platform: ReadinessPlatform = Depends(get_readiness_platform)):
    return platform.record_evidence(**body.model_dump())


@router.post("/api/v1/readiness/waivers", dependencies=_WRITE)
def add_waiver(body: WaiverRequest,
               platform: ReadinessPlatform = Depends(get_readiness_platform)):
    return platform.add_waiver(**body.model_dump())
