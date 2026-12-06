"""Capacity API routes (V1.32 #150).

Read endpoints accept the read-only key; recording samples and
running an analysis (which records a scaling decision) require the
``execute`` scope. All endpoints are rate-limited and errors use the
canonical ``{"error": ...}`` envelope (V1.30 #173). Decisions are
recommendations with guardrails — no cloud API is ever called.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_capacity_platform
from src.api.exceptions import NotFoundAPIException, ValidationAPIException
from src.api.rate_limit import check_rate_limit
from src.capacity.platform import CapacityPlatform
from src.capacity.reports import REPORT_NAMES
from src.capacity.telemetry import CapacitySample

router = APIRouter()

_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class SampleRequest(BaseModel):
    """One capacity telemetry sample; omitted metrics = not measured."""

    timestamp: str | None = None
    requests_per_minute: float | None = Field(default=None, ge=0)
    cpu_percent: float | None = Field(default=None, ge=0, le=100)
    memory_percent: float | None = Field(default=None, ge=0, le=100)
    latency_p95_ms: float | None = Field(default=None, ge=0)
    error_rate: float | None = Field(default=None, ge=0, le=1)
    queue_depth: float | None = Field(default=None, ge=0)
    active_executions: float | None = Field(default=None, ge=0)
    concurrent_agents: float | None = Field(default=None, ge=0)
    tool_calls_per_minute: float | None = Field(default=None, ge=0)
    long_running_tasks: float | None = Field(default=None, ge=0)
    provider_requests_per_minute: float | None = Field(default=None, ge=0)
    provider_tokens_per_minute: float | None = Field(default=None, ge=0)
    provider_concurrent_requests: float | None = Field(default=None, ge=0)
    db_connections: float | None = Field(default=None, ge=0)
    db_query_rate_per_minute: float | None = Field(default=None, ge=0)
    db_query_latency_ms: float | None = Field(default=None, ge=0)
    db_storage_percent: float | None = Field(default=None, ge=0, le=100)
    db_cpu_percent: float | None = Field(default=None, ge=0, le=100)
    db_memory_percent: float | None = Field(default=None, ge=0, le=100)
    replication_lag_seconds: float | None = Field(default=None, ge=0)
    storage_used_percent: float | None = Field(default=None, ge=0, le=100)
    storage_growth_percent_per_day: float | None = None
    network_mbps: float | None = Field(default=None, ge=0)
    network_connections: float | None = Field(default=None, ge=0)
    instances: float | None = Field(default=None, ge=0)

    def to_sample(self) -> CapacitySample:
        data = self.model_dump(exclude_none=True)
        return CapacitySample.from_dict(data)


class AnalyzeRequest(BaseModel):
    sample: SampleRequest | None = None
    freeze: bool = False


@router.get("/api/v1/capacity/dashboard", dependencies=_READ)
def capacity_dashboard(
    platform: CapacityPlatform = Depends(get_capacity_platform),
) -> dict:
    return platform.dashboard()


@router.get("/api/v1/capacity/config", dependencies=_READ)
def capacity_config(
    platform: CapacityPlatform = Depends(get_capacity_platform),
) -> dict:
    return {"config": platform.config.to_dict()}


@router.get("/api/v1/capacity/reports/{name}", dependencies=_READ)
def capacity_report(
    name: str,
    platform: CapacityPlatform = Depends(get_capacity_platform),
) -> dict:
    if name not in REPORT_NAMES:
        raise NotFoundAPIException(f"unknown capacity report: {name}")
    return platform.report(name)


@router.post("/api/v1/capacity/samples", dependencies=_WRITE)
def record_sample(
    request: SampleRequest,
    platform: CapacityPlatform = Depends(get_capacity_platform),
) -> dict:
    try:
        return platform.record_sample(request.to_sample())
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc


@router.post("/api/v1/capacity/analyze", dependencies=_WRITE)
def analyze_capacity(
    request: AnalyzeRequest,
    platform: CapacityPlatform = Depends(get_capacity_platform),
) -> dict:
    sample = request.sample.to_sample() if request.sample else None
    try:
        return platform.analyze(sample=sample, freeze=request.freeze)
    except ValueError as exc:
        raise ValidationAPIException(str(exc)) from exc
