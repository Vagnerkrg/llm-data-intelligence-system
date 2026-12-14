"""Deployment environment API (issue #125). Integration pending:
register router in app.py and add get_deployment_env_platform to
src/api/dependencies.py. Reads: read key; mutations: execute scope."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_deployment_env_platform
from src.api.rate_limit import check_rate_limit
from src.deployment_env.platform import DeploymentEnvPlatform
from src.deployment_env.reports import build_report

router=APIRouter()
_READ=[Depends(verify_api_key),Depends(check_rate_limit)]
_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/deployment-env/dashboard",dependencies=_READ)
def dashboard(platform: DeploymentEnvPlatform=Depends(get_deployment_env_platform)):
    return platform.dashboard()

@router.post("/api/v1/deployment-env/environments",dependencies=_WRITE)
def declare(body: Payload,platform: DeploymentEnvPlatform=Depends(get_deployment_env_platform)):
    return platform.declare_environment(body.payload or {})

@router.post("/api/v1/deployment-env/report",dependencies=_WRITE)
def report(body: Payload,kind: str="summary",platform: DeploymentEnvPlatform=Depends(get_deployment_env_platform)):
    return build_report(kind,platform)
