"""Async processing platform facade (V1.32 #158).

One object composes the cache, the queue, the workers, the alerts
and the reports. Application code and the API talk to the platform,
never to a backend directly.

Construction is explicit: :meth:`AsyncProcessingPlatform.from_configs`
builds memory or Redis backends from the validated configuration.
Workers are created but not started — starting them is a separate,
deliberate step (``start_workers()`` or ``scripts/run_worker.py``),
so importing the platform or serving the API never spawns threads
by surprise.

The platform records worker events (job completions/failures and
their durations) into bounded in-memory series used by the
dashboard, the capacity report and the latency alerts. Nothing is
invented: an empty platform reports "no data" everywhere.
"""

from __future__ import annotations

import statistics
import time
from collections import deque
from datetime import datetime, timezone

from src.cache.backends import (
    BackendUnavailableError,
    MemoryCacheBackend,
    RedisCacheBackend,
)
from src.cache.cache import Cache
from src.cache.config import CacheConfig, QueueConfig
from src.queue.alerts import AlertManager
from src.queue.backpressure import (
    BackpressurePolicy,
    enqueue_with_backpressure,
)
from src.queue.backends import (
    MemoryQueueBackend,
    QueueBackend,
    RedisQueueBackend,
)
from src.queue.dashboard import async_dashboard
from src.queue.jobs import Job, JobValidationError, job_schema_registry
from src.queue.reports import REPORT_NAMES, build_report
from src.queue.workers import (
    WorkerPool,
    bind_cache_handlers,
    default_handler_registry,
)

#: How many job durations the platform keeps for latency percentiles.
MAX_LATENCY_SAMPLES = 1000

#: How many capacity samples the platform keeps (one per snapshot).
MAX_CAPACITY_SAMPLES = 120


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AsyncProcessingPlatform:
    """Cache + queue + workers + alerts + reports, composed."""

    def __init__(
        self,
        cache: Cache,
        queue_backend: QueueBackend,
        *,
        queue_config: QueueConfig | None = None,
        cache_config: CacheConfig | None = None,
        worker_pool: WorkerPool | None = None,
        alert_manager: AlertManager | None = None,
    ) -> None:
        self.cache = cache
        self.queue_backend = queue_backend
        self.queue_config = queue_config or QueueConfig()
        self.cache_config = cache_config or CacheConfig()
        self.alert_manager = alert_manager or AlertManager()
        self._latencies: deque[float] = deque(maxlen=MAX_LATENCY_SAMPLES)
        self._capacity_history: list[dict] = []
        self._enqueued_total = 0
        self._completed_total = 0
        self._failed_total = 0
        self._consumer_errors = 0
        self._enqueue_rejected = 0
        self._registry = default_handler_registry()
        bind_cache_handlers(self.cache)
        self.worker_pool = worker_pool or WorkerPool(
            queue_backend,
            worker_count=self.queue_config.worker_count,
            registry=self._registry,
            metrics_sink=self._on_worker_event,
        )

    # -- construction ------------------------------------------------------

    @classmethod
    def from_configs(
        cls,
        cache_config: CacheConfig | None = None,
        queue_config: QueueConfig | None = None,
    ) -> "AsyncProcessingPlatform":
        """Build a platform from validated configs (fail-closed on Redis)."""
        cache_config = cache_config or CacheConfig()
        queue_config = queue_config or QueueConfig()
        for config in (cache_config, queue_config):
            violations = config.validate()
            if violations:
                raise ValueError(
                    "invalid cache/queue configuration: "
                    + "; ".join(violations)
                )
        if cache_config.backend == "redis":
            cache_backend = RedisCacheBackend(
                cache_config.redis_url,
                key_prefix=cache_config.key_prefix,
            )
        else:
            cache_backend = MemoryCacheBackend(
                max_entries=cache_config.max_entries
            )
        cache = Cache(
            cache_backend,
            namespace="app",
            default_ttl_seconds=cache_config.default_ttl_seconds,
        )
        if queue_config.backend == "redis":
            queue_backend: QueueBackend = RedisQueueBackend(
                queue_config.redis_url,
                key_prefix=queue_config.key_prefix,
            )
        else:
            queue_backend = MemoryQueueBackend()
        return cls(
            cache,
            queue_backend,
            queue_config=queue_config,
            cache_config=cache_config,
        )

    # -- jobs ---------------------------------------------------------------

    def enqueue(
        self,
        name: str,
        payload: dict,
        *,
        queue: str = "default",
        idempotency_key: str | None = None,
        max_retries: int | None = None,
        priority: int = 0,
        delay_seconds: float = 0.0,
    ) -> str:
        """Validate, apply backpressure and enqueue a job."""
        schema_problems = job_schema_registry.validate(name, payload)
        if schema_problems:
            raise JobValidationError("; ".join(schema_problems))
        job = Job(
            name=name,
            payload=payload,
            queue=queue,
            idempotency_key=idempotency_key,
            max_retries=(
                self.queue_config.default_max_retries
                if max_retries is None
                else max_retries
            ),
            priority=priority,
        )
        if delay_seconds > 0:
            job.available_at = datetime.fromtimestamp(
                time.time() + delay_seconds, tz=timezone.utc
            ).isoformat()
        policy = BackpressurePolicy(max_depth=self.queue_config.max_depth)
        try:
            job_id = enqueue_with_backpressure(
                self.queue_backend, job, policy
            )
        except Exception:
            self._enqueue_rejected += 1
            raise
        self._enqueued_total += 1
        return job_id

    def get_job(self, job_id: str) -> Job | None:
        return self.queue_backend.get(job_id)

    def requeue_dead(self, job_id: str) -> bool:
        return self.queue_backend.requeue_dead(job_id)

    def purge_queue(self, queue: str) -> int:
        return self.queue_backend.purge(queue)

    def register_handler(self, name: str, handler, schema=None) -> None:
        """Register a handler (and its payload schema) at runtime."""
        self._registry.register(name, handler)
        if schema is not None:
            job_schema_registry.register(schema)

    # -- workers ------------------------------------------------------------

    def start_workers(self) -> None:
        self.worker_pool.start()

    def stop_workers(self) -> list[bool]:
        """Graceful shutdown of every worker; one result per worker."""
        return self.worker_pool.stop()

    # -- observation ---------------------------------------------------------

    def _on_worker_event(self, event: str, fields: dict) -> None:
        duration = fields.get("duration_seconds")
        if isinstance(duration, (int, float)):
            self._latencies.append(float(duration))
        if event == "job.completed":
            self._completed_total += 1
        elif event == "job.failed":
            self._failed_total += 1
            self._consumer_errors += 1

    def _latency_percentiles(self) -> dict:
        samples = sorted(self._latencies)
        if not samples:
            return {
                "latency_p50_seconds": None,
                "latency_p95_seconds": None,
                "latency_samples": 0,
            }
        return {
            "latency_p50_seconds": round(statistics.median(samples), 4),
            "latency_p95_seconds": round(
                samples[min(len(samples) - 1, int(len(samples) * 0.95))],
                4,
            ),
            "latency_samples": len(samples),
        }

    def snapshot(self) -> dict:
        """Full observable state (no payloads, no secrets)."""
        queues: dict[str, dict] = {}
        for name in self.queue_backend.list_queues():
            depths = self.queue_backend.depth(name).as_dict()
            depths["max_depth"] = self.queue_config.max_depth
            depths["oldest_message_age_seconds"] = (
                self.queue_backend.oldest_pending_age_seconds(name)
            )
            queues[name] = depths
        if not queues:
            queues["default"] = self.queue_backend.depth("default").as_dict()
            queues["default"]["max_depth"] = self.queue_config.max_depth
            queues["default"]["oldest_message_age_seconds"] = None
        cache_stats = self.cache.stats()
        cache_snapshot = {
            **cache_stats,
            "reachable": self.cache.ping(),
            "max_entries": (
                self.cache_config.max_entries
                if self.cache.backend_name == "memory"
                else None
            ),
        }
        processing = {
            "enqueued": self._enqueued_total,
            "completed": self._completed_total,
            "failed": self._failed_total,
            "consumer_errors": self._consumer_errors,
            "enqueue_rejected": self._enqueue_rejected,
            **self._latency_percentiles(),
        }
        dlq = {
            name: [
                {
                    "job_id": job.job_id,
                    "name": job.name,
                    "attempts": job.attempts,
                    "last_error": job.last_error,
                }
                for job in self.queue_backend.list_dlq(name)
            ]
            for name in self.queue_backend.list_queues()
        }
        return {
            "generated_at": _utcnow_iso(),
            "cache": cache_snapshot,
            "queues": queues,
            "workers": self.worker_pool.health_snapshot(),
            "processing": processing,
            "dlq": dlq,
            "active_alerts": self.alert_manager.active_alerts(),
        }

    def health(self) -> dict:
        """Health summary: healthy / degraded, with the reason."""
        snapshot = self.snapshot()
        problems: list[str] = []
        if not snapshot["cache"]["reachable"]:
            problems.append("cache backend unreachable")
        stopped = [
            w["worker_id"]
            for w in snapshot["workers"]
            if w["state"] == "stopped"
        ]
        if stopped:
            problems.append(f"workers stopped: {', '.join(stopped)}")
        for name, depths in snapshot["queues"].items():
            if depths.get("dead", 0) > 0:
                problems.append(
                    f"queue {name!r} has {depths['dead']} dead job(s)"
                )
        return {
            "status": "degraded" if problems else "healthy",
            "problems": problems,
            "cache_backend": self.cache.backend_name,
            "queue_backend": self.queue_backend.backend_name,
            "workers": len(snapshot["workers"]),
            "generated_at": snapshot["generated_at"],
        }

    def dashboard(self) -> dict:
        return async_dashboard(self.snapshot())

    def evaluate_alerts(self) -> list[dict]:
        snapshot = self.snapshot()
        fired = self.alert_manager.evaluate(snapshot)
        return [alert.as_dict() for alert in fired]

    def report(self, name: str) -> dict:
        if name not in REPORT_NAMES:
            raise ValueError(
                f"unknown report {name!r}; expected one of "
                f"{', '.join(REPORT_NAMES)}"
            )
        snapshot = self.snapshot()
        if name == "capacity":
            self._capacity_history.append(
                {
                    "at": time.time(),
                    "enqueued": self._enqueued_total,
                    "completed": self._completed_total,
                }
            )
            self._capacity_history = self._capacity_history[
                -MAX_CAPACITY_SAMPLES:
            ]
            return build_report(name, snapshot, self._capacity_history)
        return build_report(name, snapshot)

    def shutdown(self) -> list[bool]:
        """Graceful shutdown of the workers (the API/process exit path)."""
        return self.stop_workers()


__all__ = [
    "AsyncProcessingPlatform",
    "BackendUnavailableError",
    "MAX_CAPACITY_SAMPLES",
    "MAX_LATENCY_SAMPLES",
]
