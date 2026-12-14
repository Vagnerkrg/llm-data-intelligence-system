"""IaC Governance API (issue #131). Reads: read key; mutations: execute.
Integration pending: register router in app.py and add
get_iac_governance_platform to src/api/dependencies.py.
No route provisions, applies, destroys or contacts a cloud provider."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_iac_governance_platform
from src.api.rate_limit import check_rate_limit
from src.iac_governance.platform import IacGovernancePlatform
from src.iac_governance.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/iac/dashboard", dependencies=_READ)
def dashboard(platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.dashboard()

@router.get("/api/v1/iac/evaluate", dependencies=_READ)
def evaluate(platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.evaluate()

@router.post("/api/v1/iac/modules", dependencies=_WRITE)
def declare_module(body: Payload, platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.declare_module(body.payload or {})

@router.post("/api/v1/iac/environments", dependencies=_WRITE)
def declare_environment(body: Payload, platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.declare_environment(body.payload or {})

@router.post("/api/v1/iac/plans", dependencies=_WRITE)
def declare_plan(body: Payload, platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.declare_plan(body.payload or {})

@router.post("/api/v1/iac/plans/approve", dependencies=_WRITE)
def approve_plan(body: Payload, platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.approve_plan(body.payload or {})

@router.post("/api/v1/iac/drift", dependencies=_WRITE)
def declare_drift(body: Payload, platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.declare_drift(body.payload or {})

@router.post("/api/v1/iac/reproducibility", dependencies=_WRITE)
def declare_reproducibility(body: Payload, platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return platform.declare_reproducibility(body.payload or {})

@router.get("/api/v1/iac/report/{kind}", dependencies=_READ)
def report(kind: str, platform: IacGovernancePlatform = Depends(get_iac_governance_platform)):
    return build_report(kind, platform)
