"""Cloud Security Hardening API (issue #130). Reads: read key; mutations: execute.
Integration pending: register router in app.py and add
get_cloud_security_platform to src/api/dependencies.py.
No route scans, changes IAM/firewall, or contacts a cloud provider."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_cloud_security_platform
from src.api.rate_limit import check_rate_limit
from src.cloud_security_hardening.platform import CloudSecurityPlatform
from src.cloud_security_hardening.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/cloud-security/dashboard", dependencies=_READ)
def dashboard(platform: CloudSecurityPlatform = Depends(get_cloud_security_platform)):
    return platform.dashboard()

@router.get("/api/v1/cloud-security/evaluate", dependencies=_READ)
def evaluate(platform: CloudSecurityPlatform = Depends(get_cloud_security_platform)):
    return platform.evaluate()

@router.post("/api/v1/cloud-security/services", dependencies=_WRITE)
def declare_service(body: Payload, platform: CloudSecurityPlatform = Depends(get_cloud_security_platform)):
    return platform.declare_service(body.payload or {})

@router.post("/api/v1/cloud-security/policies", dependencies=_WRITE)
def declare_policy(body: Payload, platform: CloudSecurityPlatform = Depends(get_cloud_security_platform)):
    return platform.declare_policy(body.payload or {})

@router.post("/api/v1/cloud-security/controls", dependencies=_WRITE)
def declare_control(body: Payload, platform: CloudSecurityPlatform = Depends(get_cloud_security_platform)):
    return platform.declare_control(body.payload or {})

@router.post("/api/v1/cloud-security/key-management", dependencies=_WRITE)
def declare_key_management(body: Payload, platform: CloudSecurityPlatform = Depends(get_cloud_security_platform)):
    return platform.declare_key_management(body.payload or {})

@router.get("/api/v1/cloud-security/report/{kind}", dependencies=_READ)
def report(kind: str, platform: CloudSecurityPlatform = Depends(get_cloud_security_platform)):
    return build_report(kind, platform)
