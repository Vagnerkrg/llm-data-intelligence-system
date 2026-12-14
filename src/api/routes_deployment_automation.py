"""API /api/v1/deployment-automation/* (issue #126).

Read: status. Execute: plan/dry-run/cancel — sempre dry-run por padrão;
nenhuma rota aplica deployment real nem contata nuvem/registry.
"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_deployment_automation_platform
from src.api.rate_limit import check_rate_limit
from src.deployment_automation.core import DeploymentRequest

router = APIRouter(prefix="/api/v1/deployment-automation", tags=["deployment-automation"])
_READ=[Depends(verify_api_key),Depends(check_rate_limit)]
_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]

class PlanBody(BaseModel):
    environment: str
    image: str
    image_digest: str
    commit_sha: str
    requested_by: str
    validated: bool = False
    validated_in: str | None = None
    previous_known_good_digest: str | None = None
    dry_run: bool | None = None
    approval: dict | None = None
    pre_checks: dict = Field(default_factory=dict)
    post_checks: dict = Field(default_factory=dict)

@router.get("/status", dependencies=_READ)
def status(platform=Depends(get_deployment_automation_platform)):
    return platform.status()

@router.post("/plan", dependencies=_WRITE)
def plan(body: PlanBody, platform=Depends(get_deployment_automation_platform)):
    result = platform.plan(DeploymentRequest(**body.model_dump()))
    if result["status"] in ("rejected", "conflict", "disabled"):
        raise HTTPException(status_code=409, detail=result)
    return result

@router.post("/deployments/{key}/dry-run", dependencies=_WRITE)
def dry_run(key: str, evidence: dict | None = None,
            platform=Depends(get_deployment_automation_platform)):
    result = platform.execute_dry_run(key, evidence)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result)
    return result

@router.post("/deployments/{key}/cancel", dependencies=_WRITE)
def cancel(key: str, by: str = "operator",
           platform=Depends(get_deployment_automation_platform)):
    result = platform.cancel(key, by)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result)
    return result
