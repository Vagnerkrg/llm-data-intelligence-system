"""Reports for cache, queue and async processing (V1.32 #158).

Every report is built from a platform snapshot, states its sample
counts, and says "no data" when there is nothing to summarise —
reports never invent numbers. The seven reports are the ones issue
#158 asks for, plus the capacity projection and the local cost
accounting (unit prices are 0.0 by default: the platform never
invents a provider bill — see ADR-019-005).
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

REPORT_NAMES = (
    "queue-health",
    "worker",
    "cache",
    "async-processing",
    "dlq",
    "capacity",
    "cost",
)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _base(report: str, snapshot: dict) -> dict:
    processing = snapshot.get("processing", {})
    return {
        "report": report,
        "generated_at": _utcnow_iso(),
        "samples": {
            "queues": len(snapshot.get("queues", {})),
            "workers": len(snapshot.get("workers", [])),
            "jobs_completed": processing.get("completed", 0),
            "jobs_failed": processing.get("failed", 0),
            "cache_requests": snapshot.get("cache", {}).get("hits", 0)
            + snapshot.get("cache", {}).get("misses", 0),
        },
    }


def queue_health_report(snapshot: dict) -> dict:
    """Per-queue depth, oldest message age and DLQ size."""
    report = _base("queue-health", snapshot)
    queues = {}
    for name, depths in snapshot.get("queues", {}).items():
        queues[name] = {
            "depth": depths,
            "oldest_message_age_seconds": depths.get(
                "oldest_message_age_seconds"
            ),
            "status": (
                "critical"
                if (depths.get("pending", 0) + depths.get("retrying", 0))
                >= depths.get("max_depth", 0)
                else "healthy"
                if depths.get("dead", 0) == 0
                else "attention"
            ),
        }
    report["queues"] = queues
    report["notes"] = (
        "No data" if not queues else f"{len(queues)} queue(s) observed."
    )
    return report


def worker_report(snapshot: dict) -> dict:
    """Worker count, health, throughput and failure counts."""
    report = _base("worker", snapshot)
    workers = snapshot.get("workers", [])
    report["workers"] = workers
    report["totals"] = {
        "workers": len(workers),
        "running": sum(
            1 for w in workers if w.get("state") == "running"
        ),
        "idle": sum(1 for w in workers if w.get("state") == "idle"),
        "stopped": sum(
            1 for w in workers if w.get("state") == "stopped"
        ),
        "jobs_processed": sum(
            w.get("jobs_processed", 0) for w in workers
        ),
        "jobs_failed": sum(w.get("jobs_failed", 0) for w in workers),
    }
    report["notes"] = (
        "No workers running."
        if not workers
        else f"{len(workers)} worker(s) observed."
    )
    return report


def cache_report(snapshot: dict) -> dict:
    """Cache backend, hit rate, usage, evictions and reachability."""
    report = _base("cache", snapshot)
    cache = snapshot.get("cache", {})
    report["cache"] = cache
    requests = cache.get("hits", 0) + cache.get("misses", 0)
    report["notes"] = (
        "Cache backend unreachable."
        if cache.get("reachable") is False
        else "No cache requests observed yet."
        if requests == 0
        else f"Hit rate {cache.get('hit_rate', 0):.1%} over "
        f"{requests} requests."
    )
    return report


def async_processing_report(snapshot: dict) -> dict:
    """Whole-platform async summary: queues, workers, cache, alerts."""
    report = _base("async-processing", snapshot)
    report["queues"] = snapshot.get("queues", {})
    report["workers"] = snapshot.get("workers", [])
    report["cache"] = snapshot.get("cache", {})
    report["processing"] = snapshot.get("processing", {})
    report["active_alerts"] = snapshot.get("active_alerts", [])
    return report


def dlq_report(snapshot: dict) -> dict:
    """Dead-letter contents per queue (job ids and errors, no payloads)."""
    report = _base("dlq", snapshot)
    dlq = snapshot.get("dlq", {})
    report["dlq"] = dlq
    total = sum(len(jobs) for jobs in dlq.values())
    report["total_dead"] = total
    report["notes"] = (
        "Dead-letter queue is empty."
        if total == 0
        else f"{total} dead job(s) waiting for inspection or requeue."
    )
    return report


def capacity_report(snapshot: dict, history: list[dict] | None = None) -> dict:
    """Capacity projection from observed enqueue/completion rates.

    ``history`` is a list of ``{"at": epoch, "enqueued": n,
    "completed": n}`` samples. With fewer than two samples the
    projection is "insufficient data" — never a straight line drawn
    from a single point.
    """
    report = _base("capacity", snapshot)
    report["history_samples"] = len(history or [])
    projection = {
        "status": "insufficient data",
        "enqueue_rate_per_minute": None,
        "completion_rate_per_minute": None,
        "projected_queue_growth_per_hour": None,
    }
    samples = history or []
    if len(samples) >= 2:
        first, last = samples[0], samples[-1]
        elapsed_minutes = max((last["at"] - first["at"]) / 60.0, 1e-9)
        enqueue_rate = (last["enqueued"] - first["enqueued"]) / elapsed_minutes
        completion_rate = (
            (last["completed"] - first["completed"]) / elapsed_minutes
        )
        projection = {
            "status": "projected",
            "enqueue_rate_per_minute": round(enqueue_rate, 2),
            "completion_rate_per_minute": round(completion_rate, 2),
            "projected_queue_growth_per_hour": round(
                (enqueue_rate - completion_rate) * 60, 2
            ),
        }
    report["projection"] = projection
    report["queues"] = snapshot.get("queues", {})
    report["workers"] = {
        "count": len(snapshot.get("workers", [])),
        "max_depth": {
            name: depths.get("max_depth")
            for name, depths in snapshot.get("queues", {}).items()
        },
    }
    return report


def cost_report(snapshot: dict) -> dict:
    """Local cost accounting.

    The deployment runs on free local infrastructure (containers on
    the operator's own hardware), so every unit price is 0.0 and
    every total is 0.0. A price is only ever a configured value —
    the platform never invents a provider bill.
    """
    report = _base("cost", snapshot)
    report["pricing"] = {
        "currency": "USD",
        "unit_prices": {
            "cache_gb_month": 0.0,
            "queue_million_messages": 0.0,
            "worker_cpu_hour": 0.0,
            "network_gb": 0.0,
        },
        "note": (
            "Local infrastructure: no managed-service bill exists. "
            "Unit prices stay 0.0 until a paid service is configured."
        ),
    }
    queues = snapshot.get("queues", {})
    total_jobs = sum(
        depths.get("pending", 0)
        + depths.get("completed", 0)
        + depths.get("failed", 0)
        for depths in queues.values()
    )
    report["usage"] = {
        "jobs_observed": total_jobs,
        "queues": len(queues),
        "workers": len(snapshot.get("workers", [])),
    }
    report["totals"] = {
        "cache": 0.0,
        "queue": 0.0,
        "workers": 0.0,
        "network": 0.0,
        "total": 0.0,
    }
    return report


REPORT_BUILDERS = {
    "queue-health": queue_health_report,
    "worker": worker_report,
    "cache": cache_report,
    "async-processing": async_processing_report,
    "dlq": dlq_report,
    "capacity": capacity_report,
    "cost": cost_report,
}


def build_report(
    name: str, snapshot: dict, history: list[dict] | None = None
) -> dict:
    """Build one of the :data:`REPORT_NAMES` reports from a snapshot."""
    if name not in REPORT_BUILDERS:
        raise ValueError(
            f"unknown report {name!r}; expected one of "
            f"{', '.join(REPORT_NAMES)}"
        )
    if name == "capacity":
        return capacity_report(snapshot, history)
    return REPORT_BUILDERS[name](snapshot)


__all__ = [
    "REPORT_BUILDERS",
    "REPORT_NAMES",
    "async_processing_report",
    "build_report",
    "cache_report",
    "capacity_report",
    "cost_report",
    "dlq_report",
    "queue_health_report",
    "worker_report",
]
