"""Business continuity API routes (V1.32 #161).

Reads accept the read-only key. Evaluations/drafts/checklists require
the execute scope. Communication drafts are never sent by the API;
they require human approval outside this system.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_bc_platform
from src.api.rate_limit import check_rate_limit
from src.bc.platform import BusinessContinuityPlatform
from src.bc.reports import REPORT_NAMES, build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class ActivationRequest(BaseModel):
    severity: str
    downtime_minutes: float | None = None
    critical_functions_down: list[str] = []


class DraftRequest(BaseModel):
    audience: str
    severity: str
    summary: str = ""
    functions: list[str] = []
    lead: str = ""


class ReturnRequest(BaseModel):
    completed: list[str] = []


@router.get("/api/v1/bc/dashboard", dependencies=_READ)
def dashboard(platform: BusinessContinuityPlatform = Depends(get_bc_platform)):
    return platform.dashboard()


@router.get("/api/v1/bc/metrics", dependencies=_READ)
def metrics(platform: BusinessContinuityPlatform = Depends(get_bc_platform)):
    return platform.metrics()


@router.get("/api/v1/bc/reports/{name}", dependencies=_READ)
def report(name: str,
           platform: BusinessContinuityPlatform = Depends(get_bc_platform)):
    return build_report(platform, name)


@router.post("/api/v1/bc/activation", dependencies=_WRITE)
def activation(body: ActivationRequest,
               platform: BusinessContinuityPlatform = Depends(get_bc_platform)):
    return platform.activation(body.severity, body.downtime_minutes,
                               body.critical_functions_down)


@router.post("/api/v1/bc/draft", dependencies=_WRITE)
def draft(body: DraftRequest,
          platform: BusinessContinuityPlatform = Depends(get_bc_platform)):
    return platform.draft(body.audience, body.severity, body.summary,
                          body.functions, body.lead)


@router.post("/api/v1/bc/return-to-operation", dependencies=_WRITE)
def return_to_operation(
        body: ReturnRequest,
        platform: BusinessContinuityPlatform = Depends(get_bc_platform)):
    return platform.return_checklist(body.completed)
