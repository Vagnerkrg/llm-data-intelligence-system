"""Security Architecture API (issue #91). Reads: read key; mutations: execute.
No route authenticates, authorizes or enforces anything at runtime."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_security_architecture_platform
from src.api.rate_limit import check_rate_limit
from src.security_architecture.platform import SecurityArchitecturePlatform
from src.security_architecture.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/security-architecture/dashboard", dependencies=_READ)
def dashboard(platform: SecurityArchitecturePlatform = Depends(get_security_architecture_platform)):
    return platform.dashboard()

@router.get("/api/v1/security-architecture/evaluate", dependencies=_READ)
def evaluate(platform: SecurityArchitecturePlatform = Depends(get_security_architecture_platform)):
    return platform.evaluate()

@router.post("/api/v1/security-architecture/declare", dependencies=_WRITE)
def declare(body: Payload, platform: SecurityArchitecturePlatform = Depends(get_security_architecture_platform)):
    return platform.declare(body.payload or {})

@router.post("/api/v1/security-architecture/approve", dependencies=_WRITE)
def approve(body: Payload, platform: SecurityArchitecturePlatform = Depends(get_security_architecture_platform)):
    return platform.approve(body.payload or {})

@router.post("/api/v1/security-architecture/security-context", dependencies=_WRITE)
def security_context(body: Payload, platform: SecurityArchitecturePlatform = Depends(get_security_architecture_platform)):
    return platform.declare_security_context(body.payload or {})

@router.get("/api/v1/security-architecture/report/{kind}", dependencies=_READ)
def report(kind: str, platform: SecurityArchitecturePlatform = Depends(get_security_architecture_platform)):
    return build_report(kind, platform)
