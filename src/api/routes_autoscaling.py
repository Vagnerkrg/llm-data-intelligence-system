"""Autoscaling API routes (V1.32 #160).

Read endpoints accept the read-only key; recording samples and
running an analysis require the ``execute`` scope. Decisions are
recommendations with guardrails — no cloud API is ever called.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_autoscaling_platform
from src.api.exceptions import NotFoundAPIException, ValidationAPIException
from src.api.rate_limit import check_rate_limit
from src.autoscaling.metrics import AutoscalingSample
from src.autoscaling.platform import AutoscalingPlatform
from src.autoscaling.reports import REPORT_NAMES

router = APIRouter()

_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class SampleRequest(BaseModel):
    timestamp: str | None = None
    cpu_percent: float | None = Field(default=None, ge=0, le=100)
    memory_percent: float | None = Field(default=None, ge=0, le=100)
    queue_depth: float | None = Field(default=None, ge=0)
    latency_p95_ms: float | None = Field(default=None, ge=0)
    throughput_per_minute: float | None = Field(default=None, ge=0)
    error_rate: float | None = Field(default=None, ge=0, le=1)
    api_instances: float | None = Field(default=None, ge=0)
    worker_instances: float | None = Field(default=None, ge=0)
    healthy_instances: float | None = Field(default=None, ge=0)
    failed_instances: float | None = Field(default=None, ge=0)
    compute_hours: float | None = Field(default=None, ge=0)

    def to_sample(self) -> AutoscalingSample:
        return AutoscalingSample.from_dict(
            self.model_dump(exclude_none=True))


class AnalyzeRequest(BaseModel):
    sample: SampleRequest | None = None
    freeze: bool = False


@router.get("/api/v1/autoscaling/dashboard", dependencies=_READ)
def autoscaling_dashboard(
    platform: AutoscalingPlatform = Depends(get_autoscaling_platform),
) -> dict:
    return platform.dashboard()


@router.get("/api/v1/autoscaling/config", dependencies=_READ)
def autoscaling_config(
    platform: AutoscalingPlatform = Depends(get_autoscaling_platform),
) -> dict:
    return {"config": platform.config.to_dict()}


@router.get("/api/v1/autoscaling/reports/{name}", dependencies=_READ)
def autoscaling_report(
    name: str,
    platform: AutoscalingPlatform = Depends(get_autoscaling_platform),
) -> dict:
    if name not in REPORT_NAMES:
        raise NotFoundAPIException(f"unknown autoscaling report: {name}")
    return platform.report(name)


@router.get("/api/v1/autoscaling/recovery/{scenario}", dependencies=_READ)
def autoscaling_recovery(
    scenario: str,
    platform: AutoscalingPlatform = Depends(get_autoscaling_platform),
) -> dict:
    try:
        return platform.recovery_plan(scenario)
    except ValueError as exc:
        raise NotFoundAPIException(str(exc)) from exc


@router.post("/api/v1/autoscaling/samples", dependencies=_WRITE)
def record_sample(
    request: SampleRequest,
    platform: AutoscalingPlatform = Depends(get_autoscaling_platform),
) -> dict:
    try:
        return platform.record_sample(request.to_sample())
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc


@router.post("/api/v1/autoscaling/analyze", dependencies=_WRITE)
def analyze_autoscaling(
    request: AnalyzeRequest,
    platform: AutoscalingPlatform = Depends(get_autoscaling_platform),
) -> dict:
    sample = request.sample.to_sample() if request.sample else None
    try:
        return platform.analyze(sample=sample, freeze=request.freeze)
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc
