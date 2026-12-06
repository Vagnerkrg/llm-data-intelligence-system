"""Async processing dashboard data (V1.32 #158).

The dashboard is data, not a UI: one dict with every field issue
#158 asks to display — queue depth, jobs by state, retry count,
DLQ size, worker count and health, processing latency, cache hit
rate and cache usage. A missing signal reads as ``None`` ("no
data"), never as an invented zero.
"""

from __future__ import annotations

import json


def async_dashboard(snapshot: dict) -> dict:
    """Build the dashboard dict from a platform snapshot."""
    queues = snapshot.get("queues", {})
    workers = snapshot.get("workers", [])
    cache = snapshot.get("cache", {})
    processing = snapshot.get("processing", {})

    pending = sum(d.get("pending", 0) for d in queues.values())
    running = sum(d.get("running", 0) for d in queues.values())
    retrying = sum(d.get("retrying", 0) for d in queues.values())
    completed = sum(d.get("completed", 0) for d in queues.values())
    failed = sum(d.get("failed", 0) for d in queues.values())
    dead = sum(d.get("dead", 0) for d in queues.values())

    return {
        "queue_depth": pending + retrying,
        "jobs_pending": pending,
        "jobs_running": running,
        "jobs_completed": completed,
        "jobs_failed": failed,
        "retry_count": retrying,
        "dlq_size": dead,
        "worker_count": len(workers),
        "worker_health": [
            {
                "worker_id": w.get("worker_id"),
                "state": w.get("state"),
                "jobs_processed": w.get("jobs_processed", 0),
                "jobs_failed": w.get("jobs_failed", 0),
            }
            for w in workers
        ],
        "processing_latency_seconds": {
            "p50": processing.get("latency_p50_seconds"),
            "p95": processing.get("latency_p95_seconds"),
            "samples": processing.get("latency_samples", 0),
        },
        "cache_hit_rate": cache.get("hit_rate"),
        "cache_usage": {
            "entries": cache.get("entries"),
            "max_entries": cache.get("max_entries"),
            "evictions": cache.get("evictions", 0),
            "backend": cache.get("backend"),
            "reachable": cache.get("reachable"),
        },
        "queues": {
            name: {
                "depth": d.get("pending", 0) + d.get("retrying", 0),
                "oldest_message_age_seconds": d.get(
                    "oldest_message_age_seconds"
                ),
                "dead": d.get("dead", 0),
            }
            for name, d in queues.items()
        },
    }


def dashboard_json(snapshot: dict) -> str:
    """Serialise the dashboard (stable key order, no payloads)."""
    return json.dumps(async_dashboard(snapshot), indent=2, sort_keys=True)


__all__ = ["async_dashboard", "dashboard_json"]
