"""Tests for the in-memory queue backend (V1.32 #158)."""

from __future__ import annotations

import json
import time

import pytest

from src.queue.backends import MemoryQueueBackend, QueueError
from src.queue.jobs import Job, JobStatus, JobValidationError


def _job(name="noop", **kwargs):
    return Job(name=name, payload=kwargs.pop("payload", {}), **kwargs)


def test_enqueue_dequeue_ack_happy_path() -> None:
    backend = MemoryQueueBackend()
    job_id = backend.enqueue(_job())
    job = backend.dequeue("default", lease_seconds=30)
    assert job is not None
    assert job.job_id == job_id
    assert job.status is JobStatus.RUNNING
    assert job.attempts == 1
    assert backend.ack(job_id) is True
    assert backend.get(job_id).status is JobStatus.COMPLETED
    depths = backend.depth("default")
    assert depths.completed == 1
    assert depths.pending == 0


def test_dequeue_empty_returns_none() -> None:
    assert MemoryQueueBackend().dequeue("default") is None


def test_priority_ordering() -> None:
    backend = MemoryQueueBackend()
    backend.enqueue(_job(priority=0))
    backend.enqueue(_job(priority=10))
    backend.enqueue(_job(priority=5))
    first = backend.dequeue("default")
    assert first is not None and first.priority == 10
    second = backend.dequeue("default")
    assert second is not None and second.priority == 5


def test_delayed_job_is_not_ready() -> None:
    backend = MemoryQueueBackend()
    job = _job()
    from datetime import datetime, timedelta, timezone

    job.available_at = (
        datetime.now(timezone.utc) + timedelta(seconds=60)
    ).isoformat()
    backend.enqueue(job)
    assert backend.dequeue("default") is None


def test_lease_expiry_returns_job_to_pending() -> None:
    backend = MemoryQueueBackend()
    job_id = backend.enqueue(_job())
    job = backend.dequeue("default", lease_seconds=1)
    assert job is not None
    assert backend.dequeue("default") is None  # leased, not visible
    time.sleep(1.1)
    assert backend.sweep_expired_leases() == 1
    again = backend.dequeue("default", lease_seconds=30)
    assert again is not None
    assert again.job_id == job_id
    assert again.attempts == 2


def test_retry_budget_then_dlq() -> None:
    backend = MemoryQueueBackend(retry_base_seconds=0)
    job_id = backend.enqueue(_job(max_retries=2))
    for attempt in range(3):
        job = backend.dequeue("default", lease_seconds=30)
        assert job is not None
        status = backend.fail(job.job_id, "boom")
        if attempt < 2:
            assert status is JobStatus.RETRYING
        else:
            assert status is JobStatus.DEAD
    assert backend.dequeue("default") is None
    dlq = backend.list_dlq("default")
    assert [j.job_id for j in dlq] == [job_id]
    assert dlq[0].last_error == "boom"


def test_requeue_dead_restores_fresh_budget() -> None:
    backend = MemoryQueueBackend(retry_base_seconds=0)
    job_id = backend.enqueue(_job(max_retries=0))
    job = backend.dequeue("default", lease_seconds=30)
    assert job is not None
    assert backend.fail(job.job_id, "boom") is JobStatus.DEAD
    assert backend.requeue_dead(job_id) is True
    restored = backend.get(job_id)
    assert restored.status is JobStatus.PENDING
    assert restored.attempts == 0
    assert backend.list_dlq("default") == []
    assert backend.dequeue("default") is not None


def test_idempotency_key_deduplicates() -> None:
    backend = MemoryQueueBackend()
    first = backend.enqueue(_job(idempotency_key="same"))
    second = backend.enqueue(_job(idempotency_key="same"))
    assert first == second
    assert backend.depth("default").pending == 1


def test_idempotency_allows_rerun_after_terminal() -> None:
    backend = MemoryQueueBackend()
    job_id = backend.enqueue(_job(idempotency_key="k"))
    job = backend.dequeue("default", lease_seconds=30)
    assert job is not None
    backend.ack(job_id)
    again = backend.enqueue(_job(idempotency_key="k"))
    assert again != job_id


def test_enqueue_rejects_invalid_jobs() -> None:
    backend = MemoryQueueBackend()
    with pytest.raises(JobValidationError):
        backend.enqueue(Job(name="", payload={}))
    with pytest.raises(QueueError):
        backend.dequeue("default", lease_seconds=0)


def test_fail_unknown_job_raises() -> None:
    with pytest.raises(QueueError):
        MemoryQueueBackend().fail("missing", "boom")


def test_purge_and_depths() -> None:
    backend = MemoryQueueBackend()
    backend.enqueue(_job(), )
    backend.enqueue(_job(queue="other"))
    assert backend.purge("default") == 1
    # list_queues() before depth(): depth() re-creates the queue state
    assert backend.list_queues() == ["other"]
    assert backend.depth("default").pending == 0
    assert backend.depth("other").pending == 1


def test_snapshot_restore_round_trip(tmp_path) -> None:
    backend = MemoryQueueBackend(retry_base_seconds=0)
    job_id = backend.enqueue(_job())
    doomed = backend.enqueue(_job(max_retries=0))
    # dequeue order is insertion order at equal priority: job_id first.
    first = backend.dequeue("default", lease_seconds=30)
    assert first is not None and first.job_id == job_id
    backend.ack(job_id)
    second = backend.dequeue("default", lease_seconds=30)
    assert second is not None and second.job_id == doomed
    assert backend.fail(doomed, "boom") is JobStatus.DEAD
    path = tmp_path / "snap.json"
    counts = backend.snapshot(str(path))
    assert counts["default"] == 2
    restored = MemoryQueueBackend(retry_base_seconds=0)
    assert restored.restore(str(path)) == {"default": 2}
    assert restored.get(job_id) is not None
    assert restored.get(job_id).status is JobStatus.COMPLETED
    assert len(restored.list_dlq("default")) == 1
    assert restored.dequeue("default") is None  # only job left is DEAD


def test_oldest_pending_age() -> None:
    backend = MemoryQueueBackend()
    assert backend.oldest_pending_age_seconds("default") is None
    backend.enqueue(_job())
    time.sleep(0.05)
    age = backend.oldest_pending_age_seconds("default")
    assert age is not None and age >= 0.05
