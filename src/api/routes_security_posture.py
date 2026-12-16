"""Declared security posture API (issue #148). Reads: read key;
mutations: execute. Router registered in src/api/app.py;
platform provided by get_security_posture_platform in dependencies."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_security_posture_platform
from src.api.rate_limit import check_rate_limit
from src.security_posture.platform import SecurityPosturePlatform
from src.security_posture.reports import build_report

router=APIRouter()
_READ=[Depends(verify_api_key),Depends(check_rate_limit)]
_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/security-posture/dashboard",dependencies=_READ)
def dashboard(environment: str="production",platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    return platform.dashboard(environment)

@router.get("/api/v1/security-posture/findings",dependencies=_READ)
def findings(environment: str | None=None,platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    return platform.findings_list(environment)

@router.get("/api/v1/security-posture/gate",dependencies=_READ)
def gate(environment: str="production",platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    return platform.gate(environment)

@router.get("/api/v1/security-posture/drift",dependencies=_READ)
def drift(environment: str="production",platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    return platform.drift(environment)

@router.post("/api/v1/security-posture/snapshots",dependencies=_WRITE)
def record_snapshot(body: Payload,platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    return platform.record_snapshot(body.payload or {})

@router.post("/api/v1/security-posture/transitions",dependencies=_WRITE)
def transition(body: Payload,platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    p=body.payload or {}
    return platform.transition(p.get("finding_id",""),p.get("to_status",""),
        actor=p.get("actor",""),owner=p.get("owner"),due_date=p.get("due_date"),
        validation_snapshot_id=p.get("validation_snapshot_id"))

@router.post("/api/v1/security-posture/exceptions",dependencies=_WRITE)
def record_exception(body: Payload,platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    return platform.record_exception(body.payload or {})

@router.get("/api/v1/security-posture/report/{kind}",dependencies=_READ)
def report(kind: str,environment: str="production",platform: SecurityPosturePlatform=Depends(get_security_posture_platform)):
    return build_report(kind,platform,environment)
