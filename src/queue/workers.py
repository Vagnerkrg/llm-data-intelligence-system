"""Workers: consume jobs, run handlers, recover from crashes.

V1.32 (#158) — Cloud Managed Cache, Queue & Asynchronous Processing.

A worker leases one job at a time from a queue, runs its handler and
acknowledges it — or fails it (retry with back-off, or dead-letter
when the retry budget is spent). A worker never deletes a job it did
not finish: on a crash the lease expires and the backend returns the
job to pending, which is the crash-recovery story.

Handlers are plain callables registered by name. The platform ships
``noop`` (pipeline validation) and the cache-maintenance handlers;
the Agent Runtime registers its own handlers as it adopts the queue
(the boundary is documented in ADR-019-005). A handler receives the
:class:`Job` and returns anything JSON-serialisable (ignored by the
worker) or raises to fail the job.

Graceful shutdown: :meth:`Worker.stop` stops taking new jobs and
waits for the job in flight to finish, up to ``shutdown_timeout_s``.
A job still running when the timeout expires keeps its lease — it
comes back through lease expiry, never silently lost.
"""

from __future__ import annotations

import resource
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from src.queue.jobs import Job
from src.queue.backends import QueueBackend, QueueError

#: How long a worker waits between empty polls.
DEFAULT_POLL_INTERVAL_SECONDS = 0.5

#: How long stop() waits for the job in flight before giving up.
DEFAULT_SHUTDOWN_TIMEOUT_SECONDS = 30.0


class UnknownJobError(QueueError):
    """No handler is registered for this job kind."""


@dataclass
class HandlerResult:
    """What a handler returned (kept small; results are not stored)."""

    job_id: str
    duration_seconds: float
    value: object = None


class HandlerRegistry:
    """Name -> handler callable, with the schema registry alongside."""

    def __init__(self) -> None:
        self._handlers: dict[str, Callable[[Job], object]] = {}

    def register(
        self, name: str, handler: Callable[[Job], object]
    ) -> None:
        self._handlers[name] = handler

    def get(self, name: str) -> Callable[[Job], object] | None:
        return self._handlers.get(name)

    def known_names(self) -> list[str]:
        return sorted(self._handlers)


def _noop_handler(job: Job) -> dict:
    return {"job_id": job.job_id, "ok": True}


def _cache_invalidate_handler(job: Job) -> dict:
    """Invalidate cache keys under a prefix.

    The cache instance is attached to the handler by the platform
    (``handler.cache = <Cache>``); without it the job fails loudly
    instead of pretending to invalidate.
    """
    cache = getattr(_cache_invalidate_handler, "cache", None)
    if cache is None:
        raise QueueError("cache.invalidate needs a cache instance")
    removed = cache.invalidate_prefix(job.payload["prefix"])
    return {"prefix": job.payload["prefix"], "removed": removed}


def _cache_warm_handler(job: Job) -> dict:
    """Recompute one cache entry through the platform's warmer."""
    warmer = getattr(_cache_warm_handler, "warmer", None)
    if warmer is None:
        raise QueueError("cache.warm needs a warmer callable")
    value = warmer(job.payload["key"])
    return {"key": job.payload["key"], "warmed": value is not None}


def bind_cache_handlers(cache, warmer=None) -> None:
    """Attach the cache (and an optional warmer) to the cache handlers.

    The handlers are module-level callables so the registry stays
    importable without a cache; the platform calls this once at
    startup. Without a binding the handlers fail loudly instead of
    pretending to invalidate or warm.
    """
    _cache_invalidate_handler.cache = cache  # type: ignore[attr-defined]
    _cache_warm_handler.warmer = warmer  # type: ignore[attr-defined]


def default_handler_registry() -> HandlerRegistry:
    """Registry with the handlers shipped by the platform."""
    registry = HandlerRegistry()
    registry.register("noop", _noop_handler)
    registry.register("cache.invalidate", _cache_invalidate_handler)
    registry.register("cache.warm", _cache_warm_handler)
    return registry


@dataclass
class WorkerHealth:
    """Observable state of one worker (no job payloads, no secrets)."""

    worker_id: str
    state: str = "idle"  # idle | running | stopping | stopped
    current_job_id: str | None = None
    jobs_processed: int = 0
    jobs_failed: int = 0
    last_job_at: str | None = None
    cpu_seconds: float = 0.0
    rss_mb: float = 0.0

    def as_dict(self) -> dict:
        return {
            "worker_id": self.worker_id,
            "state": self.state,
            "current_job_id": self.current_job_id,
            "jobs_processed": self.jobs_processed,
            "jobs_failed": self.jobs_failed,
            "last_job_at": self.last_job_at,
            "cpu_seconds": round(self.cpu_seconds, 3),
            "rss_mb": round(self.rss_mb, 1),
        }


class Worker:
    """One consumer thread: lease -> run handler -> ack/fail."""

    def __init__(
        self,
        backend: QueueBackend,
        queues: list[str] | None = None,
        *,
        worker_id: str = "worker-0",
        registry: HandlerRegistry | None = None,
        poll_interval_seconds: float = DEFAULT_POLL_INTERVAL_SECONDS,
        lease_seconds: float = 30.0,
        shutdown_timeout_seconds: float = DEFAULT_SHUTDOWN_TIMEOUT_SECONDS,
        metrics_sink: Callable[[str, dict], None] | None = None,
    ) -> None:
        self.backend = backend
        self.queues = queues or ["default"]
        self.worker_id = worker_id
        self.registry = registry or default_handler_registry()
        self.poll_interval_seconds = poll_interval_seconds
        self.lease_seconds = lease_seconds
        self.shutdown_timeout_seconds = shutdown_timeout_seconds
        self.metrics_sink = metrics_sink
        self.health = WorkerHealth(worker_id=worker_id)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._current_done = threading.Event()
        self._current_done.set()

    # -- execution -------------------------------------------------------

    def run_once(self) -> HandlerResult | None:
        """Lease and run a single job; None when every queue is empty."""
        for queue in self.queues:
            job = self.backend.dequeue(queue, lease_seconds=self.lease_seconds)
            if job is not None:
                return self._execute(job)
        return None

    def _execute(self, job: Job) -> HandlerResult:
        handler = self.registry.get(job.name)
        self.health.state = "running"
        self.health.current_job_id = job.job_id
        self._current_done.clear()
        started = time.monotonic()
        try:
            if handler is None:
                raise UnknownJobError(
                    f"no handler registered for job {job.name!r}"
                )
            value = handler(job)
            duration = time.monotonic() - started
            self.backend.ack(job.job_id)
            self.health.jobs_processed += 1
            self._emit("job.completed", job, duration)
            return HandlerResult(
                job_id=job.job_id, duration_seconds=duration, value=value
            )
        except Exception as exc:  # noqa: BLE001 - the worker must not die
            duration = time.monotonic() - started
            status = self.backend.fail(job.job_id, f"{type(exc).__name__}: {exc}")
            self.health.jobs_failed += 1
            self._emit(
                "job.failed",
                job,
                duration,
                {"error": f"{type(exc).__name__}", "status": status.value},
            )
            return HandlerResult(
                job_id=job.job_id, duration_seconds=duration, value=None
            )
        finally:
            self.health.current_job_id = None
            self.health.state = "idle"
            self.health.last_job_at = time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
            )
            self._refresh_resources()
            self._current_done.set()

    def _emit(
        self,
        event: str,
        job: Job,
        duration: float,
        extra: dict | None = None,
    ) -> None:
        if self.metrics_sink is None:
            return
        fields = {
            "job_id": job.job_id,
            "job_name": job.name,
            "queue": job.queue,
            "attempts": job.attempts,
            "duration_seconds": round(duration, 4),
        }
        if extra:
            fields.update(extra)
        try:
            self.metrics_sink(event, fields)
        except Exception:
            pass  # metrics must never break job processing

    def _refresh_resources(self) -> None:
        try:
            self.health.cpu_seconds = time.process_time()
            self.health.rss_mb = (
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
            )
        except Exception:
            pass

    # -- lifecycle -------------------------------------------------------

    def start(self) -> None:
        """Start the poll loop in a background thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name=self.worker_id, daemon=True
        )
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                result = self.run_once()
            except Exception:
                result = None
            if result is None:
                self._stop.wait(self.poll_interval_seconds)

    def stop(self) -> bool:
        """Graceful shutdown: stop polling, wait for the job in flight.

        Returns True when the worker stopped cleanly, False when the
        shutdown timeout expired (the in-flight job keeps its lease
        and returns through lease expiry).
        """
        self.health.state = "stopping"
        self._stop.set()
        finished = self._current_done.wait(self.shutdown_timeout_seconds)
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self.health.state = "stopped"
        return finished


class WorkerPool:
    """A set of workers sharing one backend and one registry."""

    def __init__(
        self,
        backend: QueueBackend,
        *,
        worker_count: int = 1,
        queues: list[str] | None = None,
        registry: HandlerRegistry | None = None,
        metrics_sink: Callable[[str, dict], None] | None = None,
    ) -> None:
        if worker_count < 1:
            raise ValueError("worker_count must be positive")
        self.backend = backend
        self.worker_count = worker_count
        self.queues = queues or ["default"]
        self.registry = registry or default_handler_registry()
        self.metrics_sink = metrics_sink
        self.workers = [
            Worker(
                backend,
                self.queues,
                worker_id=f"worker-{index}",
                registry=self.registry,
                metrics_sink=metrics_sink,
            )
            for index in range(worker_count)
        ]

    def start(self) -> None:
        for worker in self.workers:
            worker.start()

    def stop(self) -> list[bool]:
        """Graceful shutdown of every worker; one result per worker."""
        return [worker.stop() for worker in self.workers]

    def health_snapshot(self) -> list[dict]:
        return [worker.health.as_dict() for worker in self.workers]

    def totals(self) -> dict[str, int]:
        return {
            "workers": len(self.workers),
            "jobs_processed": sum(
                w.health.jobs_processed for w in self.workers
            ),
            "jobs_failed": sum(w.health.jobs_failed for w in self.workers),
            "running": sum(
                1 for w in self.workers if w.health.state == "running"
            ),
        }


__all__ = [
    "DEFAULT_POLL_INTERVAL_SECONDS",
    "DEFAULT_SHUTDOWN_TIMEOUT_SECONDS",
    "HandlerRegistry",
    "HandlerResult",
    "UnknownJobError",
    "Worker",
    "WorkerHealth",
    "WorkerPool",
    "bind_cache_handlers",
    "default_handler_registry",
]
