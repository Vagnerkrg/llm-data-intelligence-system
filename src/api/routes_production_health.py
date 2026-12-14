"""Production Health API (issue #127). Reads: read key; mutations:
execute. No route probes, pages or recovers anything."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_production_health_platform
from src.api.rate_limit import check_rate_limit
from src.production_health.platform import ProductionHealthPlatform
from src.production_health.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/production-health/dashboard", dependencies=_READ)
def dashboard(platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.dashboard()

@router.get("/api/v1/production-health/health", dependencies=_READ)
def health(platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.health()

@router.get("/api/v1/production-health/readiness", dependencies=_READ)
def readiness(platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.readiness()

@router.get("/api/v1/production-health/metrics", dependencies=_READ)
def metrics(platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.metrics()

@router.get("/api/v1/production-health/alerts", dependencies=_READ)
def alerts(platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.alerts()

@router.post("/api/v1/production-health/checks", dependencies=_WRITE)
def register_check(body: Payload, platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.register_check(body.payload or {})

@router.post("/api/v1/production-health/observations", dependencies=_WRITE)
def record_observation(body: Payload, platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.record_observation(body.payload or {})

@router.post("/api/v1/production-health/metrics", dependencies=_WRITE)
def record_metrics(body: Payload, platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.record_metrics(body.payload or {})

@router.post("/api/v1/production-health/thresholds", dependencies=_WRITE)
def declare_threshold(body: Payload, platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.declare_threshold(body.payload or {})

@router.post("/api/v1/production-health/verifications", dependencies=_WRITE)
def record_verification(body: Payload, platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.record_verification(body.payload or {})

@router.post("/api/v1/production-health/classify", dependencies=_WRITE)
def classify(body: Payload, platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return platform.classify_incident(body.payload or {})

@router.get("/api/v1/production-health/report/{kind}", dependencies=_READ)
def report(kind: str, platform: ProductionHealthPlatform = Depends(get_production_health_platform)):
    return build_report(kind, platform)
