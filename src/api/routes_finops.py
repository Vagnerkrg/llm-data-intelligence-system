"""FinOps API routes (V1.32 #162).

Read endpoints accept the read-only key; recording costs/resources
and evaluating approvals require the ``execute`` scope. Cleanup is
planned, never executed; no billing/cloud API is ever called.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_finops_platform
from src.api.exceptions import NotFoundAPIException, ValidationAPIException
from src.api.rate_limit import check_rate_limit
from src.finops.platform import FinOpsPlatform
from src.finops.reports import REPORT_NAMES

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class CostRequest(BaseModel):
    environment: str = "development"
    service: str = "api"
    category: str = "compute"
    amount: float | None = Field(default=None, ge=0)
    quantity: float | None = Field(default=None, ge=0)
    unit: str = ""
    owner: str = ""
    execution_id: str = ""
    deployment_id: str = ""
    tokens: float | None = Field(default=None, ge=0)
    jobs: float | None = Field(default=None, ge=0)
    successful_executions: float | None = Field(default=None, ge=0)
    timestamp: str = ""


class ResourceRequest(BaseModel):
    resource_id: str
    resource_type: str = "instance"
    environment: str = "development"
    owner: str = ""
    last_used_days_ago: float | None = Field(default=None, ge=0)
    utilization_percent: float | None = Field(default=None, ge=0, le=100)
    expires_in_days: float | None = None
    protected: bool = False


class ApprovalRequest(BaseModel):
    estimate: float | None = Field(default=None, ge=0)


@router.get("/api/v1/finops/dashboard", dependencies=_READ)
def finops_dashboard(
    platform: FinOpsPlatform = Depends(get_finops_platform)) -> dict:
    return platform.dashboard()


@router.get("/api/v1/finops/config", dependencies=_READ)
def finops_config(
    platform: FinOpsPlatform = Depends(get_finops_platform)) -> dict:
    return {"config": platform.config.to_dict()}


@router.get("/api/v1/finops/reports/{name}", dependencies=_READ)
def finops_report(
    name: str, month: str | None = None,
    platform: FinOpsPlatform = Depends(get_finops_platform)) -> dict:
    if name not in REPORT_NAMES:
        raise NotFoundAPIException(f"unknown finops report: {name}")
    return platform.report(name, month)


@router.get("/api/v1/finops/cleanup/{mode}", dependencies=_READ)
def finops_cleanup(
    mode: str,
    platform: FinOpsPlatform = Depends(get_finops_platform)) -> dict:
    try:
        return platform.cleanup_plan(mode)
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc


@router.post("/api/v1/finops/costs", dependencies=_WRITE)
def finops_record_cost(
    body: CostRequest,
    platform: FinOpsPlatform = Depends(get_finops_platform)) -> dict:
    try:
        return platform.record_cost(body.model_dump())
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc


@router.post("/api/v1/finops/resources", dependencies=_WRITE)
def finops_record_resource(
    body: ResourceRequest,
    platform: FinOpsPlatform = Depends(get_finops_platform)) -> dict:
    try:
        return platform.record_resource(body.model_dump())
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc


@router.post("/api/v1/finops/approval", dependencies=_WRITE)
def finops_approval(
    body: ApprovalRequest,
    platform: FinOpsPlatform = Depends(get_finops_platform)) -> dict:
    return platform.approval(body.estimate)
