"""Tests for workers, backpressure and idempotency (V1.32 #158)."""

from __future__ import annotations

import time

import pytest

from src.cache.backends import MemoryCacheBackend
from src.cache.cache import Cache
from src.queue.backends import MemoryQueueBackend
from src.queue.backpressure import (
    BackpressureError,
    BackpressurePolicy,
    enqueue_with_backpressure,
)
from src.queue.idempotency import IdempotencyStore
from src.queue.jobs import Job
from src.queue.workers import (
    UnknownJobError,
    Worker,
    WorkerPool,
    bind_cache_handlers,
    default_handler_registry,
)


def _queue_with(job, max_retries=0):
    backend = MemoryQueueBackend(retry_base_seconds=0)
    backend.enqueue(job)
    return backend


def test_worker_runs_handler_and_acks() -> None:
    registry = default_handler_registry()
    calls = []
    registry.register("noop", lambda job: calls.append(job.job_id))
    backend = _queue_with(Job(name="noop", payload={}))
    worker = Worker(backend, ["default"], registry=registry)
    result = worker.run_once()
    assert result is not None
    assert len(calls) == 1
    assert worker.health.jobs_processed == 1
    assert backend.depth("default").completed == 1


def test_worker_retries_and_dead_letters() -> None:
    registry = default_handler_registry()

    def _boom(job):
        raise RuntimeError("x")

    registry.register("noop", _boom)
    backend = _queue_with(Job(name="noop", payload={}, max_retries=1))
    worker = Worker(backend, ["default"], registry=registry)
    worker.run_once()  # attempt 1 -> RETRYING (immediately available)
    assert backend.depth("default").retrying == 1
    worker.run_once()  # attempt 2 -> budget spent -> DEAD
    assert backend.depth("default").dead == 1
    assert worker.health.jobs_failed == 2


def test_worker_unknown_job_goes_to_dlq() -> None:
    registry = default_handler_registry()
    backend = _queue_with(Job(name="mystery", payload={}, max_retries=0))
    worker = Worker(backend, ["default"], registry=registry)
    worker.run_once()
    assert backend.depth("default").dead == 1


def test_worker_run_once_empty_is_noop() -> None:
    worker = Worker(MemoryQueueBackend(), ["default"])
    assert worker.run_once() is None


def test_worker_health_report() -> None:
    worker = Worker(MemoryQueueBackend(), ["default"])
    health = worker.health.as_dict()
    assert health["state"] == "idle"
    assert health["jobs_processed"] == 0
    assert health["rss_mb"] >= 0


def test_worker_pool_processes_jobs() -> None:
    registry = default_handler_registry()
    processed = []
    registry.register("noop", lambda job: processed.append(job.job_id))
    backend = MemoryQueueBackend(retry_base_seconds=0)
    for _ in range(3):
        backend.enqueue(Job(name="noop", payload={}))
    pool = WorkerPool(backend, worker_count=2, registry=registry)
    pool.start()
    try:
        deadline = time.time() + 5
        while len(processed) < 3 and time.time() < deadline:
            time.sleep(0.05)
        assert len(processed) == 3
    finally:
        assert pool.stop() == [True, True]


def test_worker_pool_requires_workers() -> None:
    with pytest.raises(ValueError):
        WorkerPool(MemoryQueueBackend(), worker_count=0)


def test_backpressure_rejects_when_full() -> None:
    backend = MemoryQueueBackend()
    backend.enqueue(Job(name="noop", payload={}))
    policy = BackpressurePolicy(max_depth=1, mode="reject")
    with pytest.raises(BackpressureError):
        enqueue_with_backpressure(backend, Job(name="noop", payload={}), policy)
    other = enqueue_with_backpressure(
        backend,
        Job(name="noop", payload={}, queue="other"),
        BackpressurePolicy(max_depth=1),
    )
    assert other


def test_backpressure_wait_mode_times_out() -> None:
    backend = MemoryQueueBackend()
    backend.enqueue(Job(name="noop", payload={}))
    policy = BackpressurePolicy(
        max_depth=1, mode="wait", wait_timeout_seconds=0.2
    )
    started = time.monotonic()
    with pytest.raises(BackpressureError):
        enqueue_with_backpressure(backend, Job(name="noop", payload={}), policy)
    assert time.monotonic() - started >= 0.2


def test_idempotency_store_claim_and_release() -> None:
    store = IdempotencyStore(MemoryCacheBackend())
    assert store.claim("k", "job-1") is True
    assert store.claim("k", "job-2") is False
    assert store.lookup("k") == "job-1"
    assert store.release("k") is True
    assert store.claim("k", "job-2") is True
    assert store.lookup("missing") is None


def test_bind_cache_handlers() -> None:
    cache = Cache(MemoryCacheBackend(), namespace="app")
    cache.set("a:1", 1)
    cache.set("a:2", 2)

    def warmer(key: str):
        cache.set(key, "warmed")
        return "warmed"

    bind_cache_handlers(cache, warmer=warmer)
    registry = default_handler_registry()
    backend = MemoryQueueBackend(retry_base_seconds=0)
    backend.enqueue(Job(name="cache.invalidate", payload={"prefix": "a:"}))
    worker = Worker(backend, ["default"], registry=registry)
    worker.run_once()
    assert cache.get("a:1") is None
    assert cache.get("a:2") is None
    backend.enqueue(Job(name="cache.warm", payload={"key": "warm:1"}))
    worker.run_once()
    assert cache.get("warm:1") == "warmed"


def test_unknown_job_error_is_a_queue_error() -> None:
    from src.queue.backends import QueueError

    assert issubclass(UnknownJobError, QueueError)
