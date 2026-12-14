"""High availability API routes (issue #132).

Reads accept the read-only key. Assessments require the execute
scope. Everything is a local model: no infrastructure is provisioned
and no failover is executed.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_ha_platform
from src.api.rate_limit import check_rate_limit
from src.ha.platform import HAPlatform
from src.ha.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class AssessRequest(BaseModel):
    services: list[dict] | None = None
    up_samples: int | None = None
    total_samples: int | None = None


class FailoverRequest(BaseModel):
    service: str
    failed_zone: str | None = None


@router.get("/api/v1/ha/dashboard", dependencies=_READ)
def dashboard(platform: HAPlatform = Depends(get_ha_platform)):
    return platform.dashboard()


@router.get("/api/v1/ha/report", dependencies=_READ)
def report(platform: HAPlatform = Depends(get_ha_platform)):
    return build_report("summary", platform.dashboard())


@router.post("/api/v1/ha/assess", dependencies=_WRITE)
def assess(body: AssessRequest,
           platform: HAPlatform = Depends(get_ha_platform)):
    return platform.assess(body.services, body.up_samples,
                           body.total_samples)


@router.post("/api/v1/ha/failover-plan", dependencies=_WRITE)
def failover_plan(body: FailoverRequest,
                  platform: HAPlatform = Depends(get_ha_platform)):
    return platform.failover_plan(body.service, body.failed_zone)
