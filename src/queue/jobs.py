"""Job model and message-schema validation (V1.32 #158).

A job is the unit of asynchronous work: a name (which handler runs
it), a JSON payload, and the delivery guarantees around it —
idempotency key, retry budget, priority and delayed start.

Payloads are validated against a schema registry before enqueue:
known job names declare their required fields and types, and a job
whose payload does not match is rejected at the door instead of
failing inside a worker. Handlers register their schema together
with the handler itself (see :mod:`src.queue.workers`), so a new job
kind cannot be enqueued without a contract.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

#: Schema version stamped on every job. Bump when the wire format changes.
JOB_SCHEMA_VERSION = 1

#: Payloads larger than this are rejected at enqueue (a job carries
#: instructions, not bulk data — bulk data lives in the cache/store).
MAX_PAYLOAD_BYTES = 64 * 1024


class JobStatus(str, Enum):
    """Lifecycle of a job. Terminal states never move again."""

    PENDING = "pending"
    RUNNING = "running"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD = "dead"

    @property
    def is_terminal(self) -> bool:
        return self in (
            JobStatus.COMPLETED,
            JobStatus.FAILED,
            JobStatus.DEAD,
        )


class JobValidationError(ValueError):
    """The job (or its payload) violates its schema."""


@dataclass
class JobSchema:
    """The contract for one job kind: required payload fields + types."""

    name: str
    required_fields: dict[str, type] = field(default_factory=dict)
    description: str = ""

    def validate_payload(self, payload: dict) -> list[str]:
        problems: list[str] = []
        for field_name, expected_type in self.required_fields.items():
            if field_name not in payload:
                problems.append(f"missing required field {field_name!r}")
            elif not isinstance(payload[field_name], expected_type):
                problems.append(
                    f"field {field_name!r} must be "
                    f"{expected_type.__name__}, got "
                    f"{type(payload[field_name]).__name__}"
                )
        return problems


#: Built-in job kinds. ``noop`` proves the pipeline end to end;
#: ``cache.invalidate`` and ``cache.warm`` are the cache-maintenance
#: handlers shipped with the platform.
BUILTIN_JOB_SCHEMAS: dict[str, JobSchema] = {
    "noop": JobSchema(
        name="noop",
        description="No-op handler: validates the pipeline end to end.",
    ),
    "cache.invalidate": JobSchema(
        name="cache.invalidate",
        required_fields={"prefix": str},
        description="Invalidate every cache key under a prefix.",
    ),
    "cache.warm": JobSchema(
        name="cache.warm",
        required_fields={"key": str},
        description="Recompute and store one cache entry.",
    ),
}


class JobSchemaRegistry:
    """Mutable registry of job schemas (handlers register here)."""

    def __init__(self) -> None:
        self._schemas: dict[str, JobSchema] = dict(BUILTIN_JOB_SCHEMAS)

    def register(self, schema: JobSchema) -> None:
        self._schemas[schema.name] = schema

    def get(self, name: str) -> JobSchema | None:
        return self._schemas.get(name)

    def known_names(self) -> list[str]:
        return sorted(self._schemas)

    def validate(self, name: str, payload: dict) -> list[str]:
        """List every schema problem (empty = valid)."""
        schema = self._schemas.get(name)
        if schema is None:
            return [f"unknown job {name!r} (no handler registered)"]
        return schema.validate_payload(payload)


# One process-wide registry; handlers register at import/startup time.
job_schema_registry = JobSchemaRegistry()


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Job:
    """One unit of asynchronous work."""

    name: str
    payload: dict
    queue: str = "default"
    job_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    idempotency_key: str | None = None
    max_retries: int = 3
    priority: int = 0
    status: JobStatus = JobStatus.PENDING
    attempts: int = 0
    last_error: str | None = None
    available_at: str | None = None
    created_at: str = field(default_factory=_utcnow_iso)
    updated_at: str = field(default_factory=_utcnow_iso)
    schema_version: int = JOB_SCHEMA_VERSION

    def validate(self) -> list[str]:
        """List every problem with this job (empty = valid)."""
        problems: list[str] = []
        if not self.name or not self.name.strip():
            problems.append("job name must be a non-empty string")
        if not self.queue or not self.queue.strip():
            problems.append("queue name must be a non-empty string")
        if not isinstance(self.payload, dict):
            problems.append("job payload must be a JSON object")
        else:
            try:
                encoded = json.dumps(self.payload).encode("utf-8")
            except (TypeError, ValueError):
                problems.append("job payload must be JSON-serialisable")
            else:
                if len(encoded) > MAX_PAYLOAD_BYTES:
                    problems.append(
                        f"job payload is too large "
                        f"({len(encoded)} > {MAX_PAYLOAD_BYTES} bytes)"
                    )
        if self.max_retries < 0:
            problems.append("max_retries must be zero or positive")
        if not isinstance(self.priority, int):
            problems.append("priority must be an integer")
        return problems

    def touch(self) -> None:
        self.updated_at = _utcnow_iso()

    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "name": self.name,
            "queue": self.queue,
            "payload": self.payload,
            "idempotency_key": self.idempotency_key,
            "max_retries": self.max_retries,
            "priority": self.priority,
            "status": self.status.value,
            "attempts": self.attempts,
            "last_error": self.last_error,
            "available_at": self.available_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Job":
        status = data.get("status", JobStatus.PENDING.value)
        return cls(
            name=data["name"],
            payload=data.get("payload", {}),
            queue=data.get("queue", "default"),
            job_id=data.get("job_id", uuid.uuid4().hex),
            idempotency_key=data.get("idempotency_key"),
            max_retries=data.get("max_retries", 3),
            priority=data.get("priority", 0),
            status=JobStatus(status),
            attempts=data.get("attempts", 0),
            last_error=data.get("last_error"),
            available_at=data.get("available_at"),
            created_at=data.get(
                "created_at", data.get("updated_at", _utcnow_iso())
            ),
            updated_at=data.get("updated_at", _utcnow_iso()),
            schema_version=data.get("schema_version", JOB_SCHEMA_VERSION),
        )


__all__ = [
    "BUILTIN_JOB_SCHEMAS",
    "JOB_SCHEMA_VERSION",
    "MAX_PAYLOAD_BYTES",
    "Job",
    "JobSchema",
    "JobSchemaRegistry",
    "JobStatus",
    "JobValidationError",
    "job_schema_registry",
]
