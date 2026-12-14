"""Cost/Resource Baseline API (issue #129). Reads: read key; mutations: execute.
Integration pending: register router in app.py and add
get_cost_resource_baseline_platform to src/api/dependencies.py.
No route provisions, deletes, shuts down or estimates prices."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_cost_resource_baseline_platform
from src.api.rate_limit import check_rate_limit
from src.cost_resource_baseline.platform import CostResourceBaselinePlatform
from src.cost_resource_baseline.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/cost-resource-baseline/dashboard", dependencies=_READ)
def dashboard(platform: CostResourceBaselinePlatform = Depends(get_cost_resource_baseline_platform)):
    return platform.dashboard()

@router.get("/api/v1/cost-resource-baseline/evaluate", dependencies=_READ)
def evaluate(platform: CostResourceBaselinePlatform = Depends(get_cost_resource_baseline_platform)):
    return platform.evaluate()

@router.post("/api/v1/cost-resource-baseline/policies", dependencies=_WRITE)
def declare_policy(body: Payload, platform: CostResourceBaselinePlatform = Depends(get_cost_resource_baseline_platform)):
    return platform.declare_policy(body.payload or {})

@router.post("/api/v1/cost-resource-baseline/resources", dependencies=_WRITE)
def register_resource(body: Payload, platform: CostResourceBaselinePlatform = Depends(get_cost_resource_baseline_platform)):
    return platform.register_resource(body.payload or {})

@router.post("/api/v1/cost-resource-baseline/usage", dependencies=_WRITE)
def record_usage(body: Payload, platform: CostResourceBaselinePlatform = Depends(get_cost_resource_baseline_platform)):
    return platform.record_usage(body.payload or {})

@router.get("/api/v1/cost-resource-baseline/report/{kind}", dependencies=_READ)
def report(kind: str, platform: CostResourceBaselinePlatform = Depends(get_cost_resource_baseline_platform)):
    return build_report(kind, platform)
