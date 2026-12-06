"""Tests for the Redis queue backend against the fake client,
plus a real-server integration test that skips without Redis
(V1.32 #158)."""

from __future__ import annotations

import os
import time

import pytest

from src.queue.backends import RedisQueueBackend
from src.queue.jobs import Job, JobStatus
from tests.test_queue.fake_redis import FakeRedis


def _backend():
    return RedisQueueBackend("redis://localhost:6379/0", client=FakeRedis())


def test_redis_enqueue_dequeue_ack() -> None:
    backend = _backend()
    job_id = backend.enqueue(Job(name="noop", payload={}))
    job = backend.dequeue("default", lease_seconds=30)
    assert job is not None
    assert job.job_id == job_id
    assert job.attempts == 1
    assert backend.ack(job_id) is True
    assert backend.get(job_id).status is JobStatus.COMPLETED


def test_redis_priority_is_approximate_but_monotone() -> None:
    backend = _backend()
    backend.enqueue(Job(name="noop", payload={}, priority=0))
    backend.enqueue(Job(name="noop", payload={}, priority=10))
    first = backend.dequeue("default", lease_seconds=30)
    assert first is not None and first.priority == 10


def test_redis_retry_then_dlq() -> None:
    backend = RedisQueueBackend(
        "redis://localhost:6379/0",
        client=FakeRedis(),
        retry_base_seconds=0,
    )
    job_id = backend.enqueue(Job(name="noop", payload={}, max_retries=1))
    job = backend.dequeue("default", lease_seconds=30)
    assert job is not None
    assert backend.fail(job.job_id, "boom") is JobStatus.RETRYING
    again = backend.dequeue("default", lease_seconds=30)
    assert again is not None and again.job_id == job_id
    assert backend.fail(job_id, "boom") is JobStatus.DEAD
    assert [j.job_id for j in backend.list_dlq("default")] == [job_id]
    assert backend.requeue_dead(job_id) is True
    assert backend.get(job_id).status is JobStatus.PENDING


def test_redis_lease_expiry_recovers_job() -> None:
    backend = _backend()
    job_id = backend.enqueue(Job(name="noop", payload={}))
    job = backend.dequeue("default", lease_seconds=1)
    assert job is not None
    assert backend.dequeue("default") is None
    time.sleep(1.1)
    assert backend.sweep_expired_leases() == 1
    again = backend.dequeue("default", lease_seconds=30)
    assert again is not None and again.job_id == job_id


def test_redis_idempotency_deduplicates() -> None:
    backend = _backend()
    first = backend.enqueue(Job(name="noop", payload={}, idempotency_key="k"))
    second = backend.enqueue(Job(name="noop", payload={}, idempotency_key="k"))
    assert first == second
    assert backend.depth("default").pending == 1


def test_redis_depths_and_purge() -> None:
    backend = _backend()
    backend.enqueue(Job(name="noop", payload={}))
    backend.enqueue(Job(name="noop", payload={}, queue="other"))
    assert backend.depth("default").pending == 1
    assert backend.list_queues() == ["default", "other"]
    assert backend.purge("default") == 1
    assert backend.list_queues() == ["other"]
    assert backend.depth("default").pending == 0
    assert backend.depth("other").pending == 1


def test_redis_unknown_job_fails() -> None:
    backend = _backend()
    with pytest.raises(Exception):
        backend.fail("missing", "boom")


def test_redis_integration_with_real_server() -> None:
    """Real Redis when one is reachable (CI with a redis service)."""
    try:
        from redis import Redis  # type: ignore[import-untyped]
    except Exception:  # pragma: no cover - redis not installed
        pytest.skip("redis-py not installed")
    url = os.environ.get("LLM_TEST_REDIS_URL", "redis://127.0.0.1:6379/15")
    try:
        client = Redis.from_url(url, decode_responses=True, socket_timeout=2)
        client.ping()
    except Exception:  # pragma: no cover - no server in this env
        pytest.skip("no Redis reachable at " + url)
    try:
        backend = RedisQueueBackend(url, client=client)
        job_id = backend.enqueue(Job(name="noop", payload={}))
        job = backend.dequeue("default", lease_seconds=30)
        assert job is not None and job.job_id == job_id
        assert backend.ack(job_id) is True
    finally:
        client.flushdb()
