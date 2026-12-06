"""Capacity telemetry samples (V1.32 #150).

A sample is one observation of load. Every metric is optional:
``None`` means "not measured" and downstream analysis must say
"insufficient data" for that signal instead of treating it as zero.
Only ``timestamp`` is required.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# Metric name -> (min, max) accepted range. Percent metrics are 0-100.
METRIC_RANGES: dict[str, tuple[float, float]] = {
    "requests_per_minute": (0.0, float("inf")),
    "cpu_percent": (0.0, 100.0),
    "memory_percent": (0.0, 100.0),
    "latency_p95_ms": (0.0, float("inf")),
    "error_rate": (0.0, 1.0),
    "queue_depth": (0.0, float("inf")),
    "active_executions": (0.0, float("inf")),
    "concurrent_agents": (0.0, float("inf")),
    "tool_calls_per_minute": (0.0, float("inf")),
    "long_running_tasks": (0.0, float("inf")),
    "provider_requests_per_minute": (0.0, float("inf")),
    "provider_tokens_per_minute": (0.0, float("inf")),
    "provider_concurrent_requests": (0.0, float("inf")),
    "db_connections": (0.0, float("inf")),
    "db_query_rate_per_minute": (0.0, float("inf")),
    "db_query_latency_ms": (0.0, float("inf")),
    "db_storage_percent": (0.0, 100.0),
    "db_cpu_percent": (0.0, 100.0),
    "db_memory_percent": (0.0, 100.0),
    "replication_lag_seconds": (0.0, float("inf")),
    "storage_used_percent": (0.0, 100.0),
    "storage_growth_percent_per_day": (float("-inf"), float("inf")),
    "network_mbps": (0.0, float("inf")),
    "network_connections": (0.0, float("inf")),
    "instances": (0.0, float("inf")),
}

METRIC_NAMES = tuple(METRIC_RANGES)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CapacitySample:
    """One load observation; unmeasured metrics stay ``None``."""

    timestamp: str = field(default_factory=_now_iso)
    requests_per_minute: float | None = None
    cpu_percent: float | None = None
    memory_percent: float | None = None
    latency_p95_ms: float | None = None
    error_rate: float | None = None
    queue_depth: float | None = None
    active_executions: float | None = None
    concurrent_agents: float | None = None
    tool_calls_per_minute: float | None = None
    long_running_tasks: float | None = None
    provider_requests_per_minute: float | None = None
    provider_tokens_per_minute: float | None = None
    provider_concurrent_requests: float | None = None
    db_connections: float | None = None
    db_query_rate_per_minute: float | None = None
    db_query_latency_ms: float | None = None
    db_storage_percent: float | None = None
    db_cpu_percent: float | None = None
    db_memory_percent: float | None = None
    replication_lag_seconds: float | None = None
    storage_used_percent: float | None = None
    storage_growth_percent_per_day: float | None = None
    network_mbps: float | None = None
    network_connections: float | None = None
    instances: float | None = None

    def validate(self) -> list[str]:
        problems: list[str] = []
        try:
            datetime.fromisoformat(self.timestamp)
        except (TypeError, ValueError):
            problems.append(f"invalid timestamp: {self.timestamp!r}")
        for name, (low, high) in METRIC_RANGES.items():
            value = getattr(self, name)
            if value is None:
                continue
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                problems.append(f"{name} must be a number")
            elif not low <= float(value) <= high:
                problems.append(f"{name}={value} outside [{low}, {high}]")
        return problems

    def measured(self) -> dict[str, float]:
        """Only the metrics that were actually measured."""
        return {
            name: float(getattr(self, name))
            for name in METRIC_NAMES
            if getattr(self, name) is not None
        }

    def to_dict(self) -> dict:
        data: dict = {"timestamp": self.timestamp}
        data.update(self.measured())
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "CapacitySample":
        kwargs = {
            name: data[name] for name in METRIC_NAMES if data.get(name) is not None
        }
        return cls(timestamp=str(data.get("timestamp") or _now_iso()), **kwargs)


def utilization(sample: CapacitySample) -> float | None:
    """Overall utilization 0-1 from cpu/memory, or None if unmeasured."""
    values = [
        v / 100.0
        for v in (sample.cpu_percent, sample.memory_percent)
        if v is not None
    ]
    return max(values) if values else None
