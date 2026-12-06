"""Prometheus exposition of platform metrics.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

The API exposes ``GET /metrics`` in Prometheus text format so a
free, self-hosted Prometheus (see ``docker/observability/``) can
scrape the service — the same endpoint any provider's managed
scraper consumes later, without code changes. The registry is
built fresh from a snapshot on every call: no global state, no
leak between requests, and tests assert on the rendered text.

Metrics (all prefixed ``llm_``):

- ``llm_executions_total`` — executions by outcome (success/failure);
- ``llm_execution_duration_seconds`` — histogram of execution time;
- ``llm_process_cpu_percent`` / ``llm_process_memory_percent`` /
  ``llm_process_disk_percent`` — host resource gauges (psutil);
- ``llm_build_info`` — version label.
"""

from __future__ import annotations

from typing import List, Optional

import psutil
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
)

from src.config import settings


def resource_snapshot() -> dict[str, float]:
    """Read current host resource usage (psutil)."""
    return {
        "cpu_percent": float(psutil.cpu_percent(interval=0.0)),
        "memory_percent": float(psutil.virtual_memory().percent),
        "disk_percent": float(psutil.disk_usage("/").percent),
    }


def render_prometheus_text(
    *,
    executions_successful: int = 0,
    executions_failed: int = 0,
    durations_seconds: Optional[List[float]] = None,
    resources: Optional[dict[str, float]] = None,
    version: Optional[str] = None,
) -> str:
    """Render the platform metrics in Prometheus text format."""
    registry = CollectorRegistry()

    executions = Counter(
        "llm_executions",
        "Total executions by outcome.",
        ["outcome"],
        registry=registry,
    )
    executions.labels(outcome="success").inc(executions_successful)
    executions.labels(outcome="failure").inc(executions_failed)

    duration = Histogram(
        "llm_execution_duration_seconds",
        "Execution duration in seconds.",
        buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0),
        registry=registry,
    )
    for value in durations_seconds or []:
        duration.observe(value)

    snapshot = resources if resources is not None else resource_snapshot()
    cpu = Gauge(
        "llm_process_cpu_percent",
        "Host CPU usage percent.",
        registry=registry,
    )
    cpu.set(snapshot.get("cpu_percent", 0.0))
    memory = Gauge(
        "llm_process_memory_percent",
        "Host memory usage percent.",
        registry=registry,
    )
    memory.set(snapshot.get("memory_percent", 0.0))
    disk = Gauge(
        "llm_process_disk_percent",
        "Host disk usage percent.",
        registry=registry,
    )
    disk.set(snapshot.get("disk_percent", 0.0))

    info = Info("llm_build", "Build information.", registry=registry)
    info.info({"version": version or settings.version})

    return generate_latest(registry).decode("utf-8")
