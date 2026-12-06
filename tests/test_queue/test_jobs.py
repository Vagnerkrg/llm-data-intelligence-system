"""Tests for jobs and message-schema validation (V1.32 #158)."""

from __future__ import annotations

import pytest

from src.queue.jobs import (
    Job,
    JobSchema,
    JobSchemaRegistry,
    JobStatus,
    JobValidationError,
    job_schema_registry,
)


def test_job_round_trip_json() -> None:
    job = Job(
        name="noop",
        payload={"a": 1},
        queue="default",
        idempotency_key="k-1",
        max_retries=2,
        priority=5,
    )
    restored = Job.from_dict(job.to_dict())
    assert restored == job
    assert restored.status is JobStatus.PENDING


def test_job_validation_problems() -> None:
    assert Job(name="", payload={}).validate() != []
    assert Job(name="x", payload={}, queue="").validate() != []
    assert Job(name="x", payload={"bad": object()}).validate() != []
    assert Job(name="x", payload={}, max_retries=-1).validate() != []
    assert Job(name="x", payload={}, priority="high").validate() != []  # type: ignore[arg-type]
    assert Job(name="noop", payload={}).validate() == []
    big = Job(name="x", payload={"blob": "x" * 70000})
    assert big.validate() != []


def test_schema_registry_validates_known_jobs() -> None:
    assert job_schema_registry.validate("noop", {}) == []
    assert job_schema_registry.validate("cache.invalidate", {}) != []
    assert (
        job_schema_registry.validate("cache.invalidate", {"prefix": "a:"})
        == []
    )
    assert job_schema_registry.validate(
        "cache.invalidate", {"prefix": 3}
    ) != []
    assert job_schema_registry.validate("unknown-job", {}) != []


def test_schema_registry_registers_new_kinds() -> None:
    registry = JobSchemaRegistry()
    registry.register(
        JobSchema(name="custom", required_fields={"x": int})
    )
    assert registry.validate("custom", {"x": 1}) == []
    assert registry.validate("custom", {}) != []
    assert "custom" in registry.known_names()


def test_job_status_terminal_states() -> None:
    assert JobStatus.COMPLETED.is_terminal
    assert JobStatus.FAILED.is_terminal
    assert JobStatus.DEAD.is_terminal
    assert not JobStatus.PENDING.is_terminal
    assert not JobStatus.RUNNING.is_terminal
    assert not JobStatus.RETRYING.is_terminal


def test_job_validation_error_is_a_value_error() -> None:
    assert issubclass(JobValidationError, ValueError)
