"""Autoscaling metrics snapshot (V1.32 #160).

A metric that was not measured is ``None`` — never invented. The
controller answers "insufficient data" when no signal is present.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime, timezone

_NUMERIC = (
    "cpu_percent", "memory_percent", "queue_depth", "latency_p95_ms",
    "throughput_per_minute", "error_rate", "api_instances",
    "worker_instances", "healthy_instances", "failed_instances",
    "compute_hours",
)


@dataclass(frozen=True)
class AutoscalingSample:
    timestamp: str | None = None
    cpu_percent: float | None = None
    memory_percent: float | None = None
    queue_depth: float | None = None
    latency_p95_ms: float | None = None
    throughput_per_minute: float | None = None
    error_rate: float | None = None
    api_instances: float | None = None
    worker_instances: float | None = None
    healthy_instances: float | None = None
    failed_instances: float | None = None
    compute_hours: float | None = None

    def validate(self) -> None:
        for name in _NUMERIC:
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} must be >= 0")
        for name in ("cpu_percent", "memory_percent"):
            value = getattr(self, name)
            if value is not None and value > 100:
                raise ValueError(f"{name} must be <= 100")
        if self.error_rate is not None and self.error_rate > 1:
            raise ValueError("error_rate must be <= 1")

    @property
    def has_signal(self) -> bool:
        return any(getattr(self, n) is not None for n in _NUMERIC)

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)
                if getattr(self, f.name) is not None}

    @classmethod
    def from_dict(cls, data: dict) -> "AutoscalingSample":
        known = {f.name for f in fields(cls)}
        sample = cls(**{k: v for k, v in data.items() if k in known})
        sample.validate()
        return sample


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
