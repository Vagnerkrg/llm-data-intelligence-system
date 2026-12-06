"""Performance dashboard (V1.32 #151).

Builds the dashboard payload the issue lists: P50/P75/P95/P99,
throughput, requests, concurrent executions, error rate, CPU,
memory, database latency, provider latency, cognitive latency,
bottlenecks and performance regressions. Every figure comes from
the runs the platform recorded; when there is nothing to show,
the dashboard says so (``runs_considered: 0`` and empty lists)
instead of showing zeros dressed up as measurements.
"""

from __future__ import annotations

from src.performance.bottlenecks import detect_bottlenecks
from src.performance.harness import LoadRun


def build_dashboard(
    runs: list[LoadRun],
    *,
    regression_run_ids: list[str] | None = None,
    max_cpu_percent: float = 90.0,
    max_memory_percent: float = 90.0,
) -> dict[str, object]:
    """Build the dashboard payload from ``runs`` (newest run first)."""
    flagged = set(regression_run_ids or [])
    if not runs:
        return {
            "runs_considered": 0,
            "latest_run_id": None,
            "latency": {
                "p50_ms": None,
                "p75_ms": None,
                "p95_ms": None,
                "p99_ms": None,
            },
            "throughput_rps": None,
            "requests": 0,
            "concurrent_executions": 0,
            "error_rate": None,
            "cpu_percent": None,
            "memory_percent": None,
            "database_latency_p95_ms": None,
            "provider_latency_p95_ms": None,
            "cognitive_latency_p95_ms": None,
            "bottlenecks": [],
            "regressions": [],
        }

    latest = runs[-1]
    metrics = latest.metrics
    resources = metrics.resources_end
    stages = metrics.stages

    def _stage_p95(name: str) -> float | None:
        stats = stages.get(name)
        return stats.p95_ms if stats is not None else None

    return {
        "runs_considered": len(runs),
        "latest_run_id": latest.run_id,
        "latency": {
            "p50_ms": metrics.latency.p50_ms,
            "p75_ms": metrics.latency.p75_ms,
            "p95_ms": metrics.latency.p95_ms,
            "p99_ms": metrics.latency.p99_ms,
        },
        "throughput_rps": metrics.throughput_rps,
        "requests": metrics.requests,
        "concurrent_executions": metrics.concurrent_executions,
        "error_rate": metrics.error_rate,
        "cpu_percent": (resources.cpu_percent if resources is not None else None),
        "memory_percent": (resources.memory_percent if resources is not None else None),
        "database_latency_p95_ms": _stage_p95("database"),
        "provider_latency_p95_ms": _stage_p95("provider"),
        "cognitive_latency_p95_ms": _stage_p95("cognitive_pipeline"),
        "bottlenecks": [
            item.to_dict()
            for item in detect_bottlenecks(
                latest,
                max_cpu_percent=max_cpu_percent,
                max_memory_percent=max_memory_percent,
            )
        ],
        "regressions": [run.run_id for run in runs if run.run_id in flagged],
    }
