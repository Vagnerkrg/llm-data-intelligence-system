"""Async processing API routes (V1.32 #158).

Read endpoints accept the read-only key; every endpoint that
changes state (enqueue, requeue, cache invalidation) requires the
``execute`` scope. All endpoints are rate-limited, like the rest of
the V1 API, and every error uses the canonical ``{"error": ...}``
envelope (V1.30 #173).

Job payloads are never echoed back in responses — only the job id,
name, queue, status and counters travel over the API.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_async_platform
from src.api.exceptions import (
    APIException,
    NotFoundAPIException,
    ValidationAPIException,
)
from src.api.rate_limit import check_rate_limit
from src.queue.backends import BackendUnavailableError, QueueError
from src.queue.backpressure import BackpressureError
from src.queue.jobs import JobValidationError
from src.queue.platform import AsyncProcessingPlatform
from src.queue.reports import REPORT_NAMES

router = APIRouter()


class EnqueueJobRequest(BaseModel):
    """Enqueue one job (payload must match the job's schema)."""

    name: str = Field(..., min_length=1, description="Registered job kind")
    payload: dict = Field(default_factory=dict)
    queue: str = Field(default="default", min_length=1)
    idempotency_key: str | None = None
    max_retries: int | None = Field(default=None, ge=0)
    priority: int = 0
    delay_seconds: float = Field(default=0.0, ge=0.0)


class EnqueueJobResponse(BaseModel):
    job_id: str
    name: str
    queue: str
    status: str


class JobStatusResponse(BaseModel):
    job_id: str
    name: str
    queue: str
    status: str
    attempts: int
    max_retries: int
    last_error: str | None = None
    created_at: str
    updated_at: str


class InvalidateCacheRequest(BaseModel):
    prefix: str = Field(..., min_length=1)


class InvalidateCacheResponse(BaseModel):
    prefix: str
    removed: int


def _platform(
    platform: AsyncProcessingPlatform = Depends(get_async_platform),
) -> AsyncProcessingPlatform:
    return platform


@router.get(
    "/api/v1/async/health",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Async platform health",
    tags=["async"],
)
def async_health(platform: AsyncProcessingPlatform = Depends(_platform)):
    """Health of the cache, the queue and the workers."""
    try:
        return platform.health()
    except BackendUnavailableError as exc:
        raise APIException(
            "async backend unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="BACKEND_UNAVAILABLE",
            category="unavailable",
        ) from exc


@router.get(
    "/api/v1/async/dashboard",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Async processing dashboard",
    tags=["async"],
)
def async_dashboard(platform: AsyncProcessingPlatform = Depends(_platform)):
    """Queue depth, jobs by state, workers, latency and cache usage."""
    return platform.dashboard()


@router.get(
    "/api/v1/async/queue",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Queue depths",
    tags=["async"],
)
def async_queues(platform: AsyncProcessingPlatform = Depends(_platform)):
    """Depth by queue (no job payloads)."""
    return {"queues": platform.snapshot()["queues"]}


@router.post(
    "/api/v1/async/jobs",
    response_model=EnqueueJobResponse,
    dependencies=[
        Depends(require_execute_scope),
        Depends(check_rate_limit),
    ],
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enqueue a job",
    tags=["async"],
)
def enqueue_job(
    request: EnqueueJobRequest,
    platform: AsyncProcessingPlatform = Depends(_platform),
) -> EnqueueJobResponse:
    """Validate the payload against the job schema and enqueue it."""
    try:
        job_id = platform.enqueue(
            request.name,
            request.payload,
            queue=request.queue,
            idempotency_key=request.idempotency_key,
            max_retries=request.max_retries,
            priority=request.priority,
            delay_seconds=request.delay_seconds,
        )
    except JobValidationError as exc:
        raise ValidationAPIException(str(exc)) from exc
    except BackpressureError as exc:
        raise APIException(
            str(exc),
            status_code=429,
            error_code="QUEUE_FULL",
            category="rate_limit",
        ) from exc
    job = platform.get_job(job_id)
    if job is None:  # pragma: no cover - enqueue just stored it
        raise APIException(
            "job was enqueued but cannot be read back",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="INTERNAL_ERROR",
        )
    return EnqueueJobResponse(
        job_id=job.job_id,
        name=job.name,
        queue=job.queue,
        status=job.status.value,
    )


@router.get(
    "/api/v1/async/jobs/{job_id}",
    response_model=JobStatusResponse,
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Job status",
    tags=["async"],
)
def job_status(
    job_id: str,
    platform: AsyncProcessingPlatform = Depends(_platform),
) -> JobStatusResponse:
    """Status of one job (payloads are never returned)."""
    job = platform.get_job(job_id)
    if job is None:
        raise NotFoundAPIException(f"job {job_id!r} not found")
    return JobStatusResponse(
        job_id=job.job_id,
        name=job.name,
        queue=job.queue,
        status=job.status.value,
        attempts=job.attempts,
        max_retries=job.max_retries,
        last_error=job.last_error,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post(
    "/api/v1/async/jobs/{job_id}/requeue",
    response_model=JobStatusResponse,
    dependencies=[
        Depends(require_execute_scope),
        Depends(check_rate_limit),
    ],
    status_code=status.HTTP_200_OK,
    summary="Requeue a dead job",
    tags=["async"],
)
def requeue_job(
    job_id: str,
    platform: AsyncProcessingPlatform = Depends(_platform),
) -> JobStatusResponse:
    """Move a dead job back to pending with a fresh retry budget."""
    job = platform.get_job(job_id)
    if job is None:
        raise NotFoundAPIException(f"job {job_id!r} not found")
    if job.status.value != "dead":
        raise ValidationAPIException(
            f"only a dead job can be requeued (job is {job.status.value})"
        )
    platform.requeue_dead(job_id)
    return job_status(job_id, platform)


@router.get(
    "/api/v1/async/cache/stats",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Cache statistics",
    tags=["async"],
)
def cache_stats(platform: AsyncProcessingPlatform = Depends(_platform)):
    """Cache counters (never key material)."""
    return platform.cache.stats()


@router.post(
    "/api/v1/async/cache/invalidate",
    response_model=InvalidateCacheResponse,
    dependencies=[
        Depends(require_execute_scope),
        Depends(check_rate_limit),
    ],
    status_code=status.HTTP_200_OK,
    summary="Invalidate cache keys by prefix",
    tags=["async"],
)
def invalidate_cache(
    request: InvalidateCacheRequest,
    platform: AsyncProcessingPlatform = Depends(_platform),
) -> InvalidateCacheResponse:
    """Delete every cache key under ``prefix``."""
    try:
        removed = platform.cache.invalidate_prefix(request.prefix)
    except (ValueError, QueueError) as exc:
        raise ValidationAPIException(str(exc)) from exc
    return InvalidateCacheResponse(prefix=request.prefix, removed=removed)


@router.get(
    "/api/v1/async/reports/{name}",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Async processing report",
    tags=["async"],
)
def async_report(
    name: str,
    platform: AsyncProcessingPlatform = Depends(_platform),
):
    """One of the seven async reports (see ``REPORT_NAMES``)."""
    if name not in REPORT_NAMES:
        raise NotFoundAPIException(
            f"unknown report {name!r}; expected one of "
            f"{', '.join(REPORT_NAMES)}"
        )
    return platform.report(name)


@router.get(
    "/api/v1/async/alerts",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
    status_code=status.HTTP_200_OK,
    summary="Async processing alerts",
    tags=["async"],
)
def async_alerts(platform: AsyncProcessingPlatform = Depends(_platform)):
    """Alerts that fired on the latest snapshot evaluation."""
    return {
        "alerts": platform.evaluate_alerts(),
        "active": platform.alert_manager.active_alerts(),
    }


__all__ = ["router"]
