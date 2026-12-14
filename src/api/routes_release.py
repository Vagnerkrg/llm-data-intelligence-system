"""Release API routes (V1.32 #164).

Read endpoints accept the read-only key; recording evidence and
blockers requires the ``execute`` scope. The gate never deploys,
tags or publishes: it only reports READY / NOT READY from evidence.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_release_platform
from src.api.rate_limit import check_rate_limit
from src.release.platform import ReleasePlatform
from src.release.reports import REPORT_NAMES

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class EvidenceRequest(BaseModel):
    issue: int
    item: str
    status: str
    source: str = ""
    detail: str = ""
    timestamp: str = ""


class BlockerRequest(BaseModel):
    title: str
    issue: int | None = None
    severity: str = "critical"
    open: bool = True
    detail: str = ""


@router.get("/api/v1/release/catalog", dependencies=_READ)
def catalog(platform: ReleasePlatform = Depends(get_release_platform)):
    return platform.catalog()


@router.get("/api/v1/release/evaluate", dependencies=_READ)
def evaluate(platform: ReleasePlatform = Depends(get_release_platform)):
    return platform.evaluate()


@router.get("/api/v1/release/gate", dependencies=_READ)
def gate(platform: ReleasePlatform = Depends(get_release_platform)):
    return platform.gate()


@router.get("/api/v1/release/dashboard", dependencies=_READ)
def dashboard(platform: ReleasePlatform = Depends(get_release_platform)):
    return platform.dashboard()


@router.get("/api/v1/release/rollout", dependencies=_READ)
def rollout(platform: ReleasePlatform = Depends(get_release_platform)):
    return platform.rollout_plan()


@router.get("/api/v1/release/notes", dependencies=_READ)
def notes(platform: ReleasePlatform = Depends(get_release_platform)):
    return {"markdown": platform.release_notes(), "cost": 0.0}


@router.get("/api/v1/release/reports/{name}", dependencies=_READ)
def report(name: str,
           platform: ReleasePlatform = Depends(get_release_platform)):
    if name not in REPORT_NAMES:
        return {"error": f"unknown report: {name}",
                "available": list(REPORT_NAMES)}
    return platform.report(name)


@router.post("/api/v1/release/evidence", dependencies=_WRITE)
def record_evidence(body: EvidenceRequest,
                    platform: ReleasePlatform = Depends(get_release_platform)):
    return platform.record_evidence(body.issue, body.item, body.status,
                                    body.source, body.detail, body.timestamp)


@router.post("/api/v1/release/blockers", dependencies=_WRITE)
def record_blocker(body: BlockerRequest,
                   platform: ReleasePlatform = Depends(get_release_platform)):
    return platform.record_blocker(body.title, body.issue, body.severity,
                                   body.open, body.detail)
