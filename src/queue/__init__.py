"""Queue, workers and async processing package (V1.32 #158)."""

from src.queue.alerts import Alert, AlertManager, AlertRule, RULES
from src.queue.backpressure import (
    BackpressureError,
    BackpressurePolicy,
    enqueue_with_backpressure,
)
from src.queue.backends import (
    MemoryQueueBackend,
    QueueBackend,
    QueueDepths,
    QueueError,
    RedisQueueBackend,
    retry_delay_seconds,
)
from src.queue.dashboard import async_dashboard
from src.queue.idempotency import IdempotencyStore
from src.queue.jobs import (
    Job,
    JobSchema,
    JobSchemaRegistry,
    JobStatus,
    JobValidationError,
    job_schema_registry,
)
from src.queue.platform import AsyncProcessingPlatform
from src.queue.reports import REPORT_NAMES, build_report
from src.queue.workers import (
    HandlerRegistry,
    Worker,
    WorkerHealth,
    WorkerPool,
    bind_cache_handlers,
    default_handler_registry,
)

__all__ = [
    "Alert",
    "AlertManager",
    "AlertRule",
    "AsyncProcessingPlatform",
    "BackpressureError",
    "BackpressurePolicy",
    "HandlerRegistry",
    "IdempotencyStore",
    "Job",
    "JobSchema",
    "JobSchemaRegistry",
    "JobStatus",
    "JobValidationError",
    "MemoryQueueBackend",
    "QueueBackend",
    "QueueDepths",
    "QueueError",
    "RULES",
    "REPORT_NAMES",
    "RedisQueueBackend",
    "Worker",
    "WorkerHealth",
    "WorkerPool",
    "async_dashboard",
    "bind_cache_handlers",
    "build_report",
    "default_handler_registry",
    "enqueue_with_backpressure",
    "job_schema_registry",
    "retry_delay_seconds",
]
