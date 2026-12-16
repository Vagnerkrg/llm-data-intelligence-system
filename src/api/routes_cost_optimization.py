"""Cost optimization API (issue #149). Reads: read key; mutations: execute."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_cost_optimization_platform
from src.api.rate_limit import check_rate_limit
from src.cost_optimization.platform import CostOptimizationPlatform
from src.cost_optimization.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/cost-optimization/dashboard", dependencies=_READ)
def dashboard(platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return platform.dashboard()

@router.post("/api/v1/cost-optimization/opportunities", dependencies=_WRITE)
def register(body: Payload, platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return platform.register_opportunity(body.payload or {})

@router.post("/api/v1/cost-optimization/opportunities/{opp_id}/analyze", dependencies=_WRITE)
def analyze(opp_id: str, platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return platform.analyze(opp_id)

@router.post("/api/v1/cost-optimization/opportunities/{opp_id}/approve", dependencies=_WRITE)
def approve(opp_id: str, body: Payload, platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return platform.approve(opp_id, body.payload or {})

@router.post("/api/v1/cost-optimization/opportunities/{opp_id}/implement", dependencies=_WRITE)
def implement(opp_id: str, body: Payload, platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return platform.record_implementation(opp_id, body.payload or {})

@router.post("/api/v1/cost-optimization/opportunities/{opp_id}/verify", dependencies=_WRITE)
def verify(opp_id: str, body: Payload, platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    platform.begin_verification(opp_id)
    return platform.verify(opp_id, body.payload or {})

@router.post("/api/v1/cost-optimization/exceptions", dependencies=_WRITE)
def exception(body: Payload, platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return platform.register_exception(body.payload or {})

@router.post("/api/v1/cost-optimization/reviews", dependencies=_WRITE)
def review(body: Payload, platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return platform.record_review(body.payload or {})

@router.post("/api/v1/cost-optimization/report", dependencies=_WRITE)
def report(body: Payload, kind: str = "summary",
           platform: CostOptimizationPlatform = Depends(get_cost_optimization_platform)):
    return build_report(kind, platform)
