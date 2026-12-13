"""Autoscaling reports (V1.32 #160).

Every report states its sample count; with no samples the answer is
"insufficient data" instead of invented numbers. Costs are 0.0
unless the operator declared a price.
"""
from __future__ import annotations

from .config import AutoscalingConfig, POOLS

REPORT_NAMES = ("capacity", "autoscaling", "performance",
                "resource_utilization", "cost")


def _avg(samples, key):
    values = [s[key] for s in samples if s.get(key) is not None]
    return sum(values) / len(values) if values else None


def build_report(name: str, config: AutoscalingConfig,
                 samples: list[dict], events: list[dict]) -> dict:
    if name not in REPORT_NAMES:
        raise ValueError(f"unknown autoscaling report: {name}")
    base = {"report": name, "samples": len(samples),
            "environment": config.environment}
    if not samples and name != "autoscaling":
        return {**base, "status": "insufficient data"}
    if name == "capacity":
        return {**base, "status": "ok", "pools": {
            p: {"current": config.pool_limits(p).current_instances,
                "min": config.pool_limits(p).min_instances,
                "max": config.pool_limits(p).max_instances}
            for p in POOLS}}
    if name == "autoscaling":
        actions = {}
        for event in events:
            actions[event.get("action", "?")] = \
                actions.get(event.get("action", "?"), 0) + 1
        return {**base, "status": "ok", "events": len(events),
                "actions": actions,
                "failures": sum(1 for e in events
                                if e.get("action") == "scaling_failure")}
    if name == "performance":
        return {**base, "status": "ok",
                "avg_latency_p95_ms": _avg(samples, "latency_p95_ms"),
                "avg_throughput_per_minute":
                    _avg(samples, "throughput_per_minute"),
                "avg_error_rate": _avg(samples, "error_rate")}
    if name == "resource_utilization":
        return {**base, "status": "ok",
                "avg_cpu_percent": _avg(samples, "cpu_percent"),
                "avg_memory_percent": _avg(samples, "memory_percent"),
                "avg_queue_depth": _avg(samples, "queue_depth"),
                "compute_hours": _avg(samples, "compute_hours")}
    total = sum(config.pool_limits(p).current_instances for p in POOLS)
    return {**base, "status": "ok",
            "instances": total,
            "api_cost_monthly": config.monthly_cost(
                config.pool_limits("api").current_instances),
            "worker_cost_monthly": config.monthly_cost(
                config.pool_limits("worker").current_instances),
            "total_cost_monthly": config.monthly_cost(total),
            "monthly_budget": config.monthly_budget}
