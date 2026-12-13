"""Autoscaling alerts (V1.32 #160). Never fires without data."""
from __future__ import annotations

from .config import AutoscalingConfig, POOLS
from .metrics import AutoscalingSample


def evaluate_alerts(config: AutoscalingConfig,
                    sample: AutoscalingSample,
                    failures: int = 0) -> list[dict]:
    alerts = []

    def add(name, severity, detail):
        alerts.append({"name": name, "severity": severity,
                       "detail": detail})

    if sample.cpu_percent is not None:
        if sample.cpu_percent >= 95:
            add("cpu_saturation", "critical",
                f"cpu {sample.cpu_percent:g}%")
        elif sample.cpu_percent >= config.cpu_scale_up_percent:
            add("cpu_high", "warning", f"cpu {sample.cpu_percent:g}%")
    if sample.memory_percent is not None:
        if sample.memory_percent >= 95:
            add("memory_saturation", "critical",
                f"memory {sample.memory_percent:g}%")
        elif sample.memory_percent >= config.memory_scale_up_percent:
            add("memory_high", "warning",
                f"memory {sample.memory_percent:g}%")
    if (sample.queue_depth is not None
            and sample.queue_depth >= config.queue_saturation_depth):
        add("queue_saturation", "critical",
            f"queue depth {sample.queue_depth:g}")
    for pool in POOLS:
        limits = config.pool_limits(pool)
        if limits.current_instances >= limits.max_instances:
            add("instance_limit", "warning",
                f"{pool} at max {limits.max_instances}")
    if failures > 0:
        add("scaling_failure", "critical", f"{failures} scaling failures")
    if config.monthly_budget > 0:
        total = sum(config.pool_limits(p).current_instances for p in POOLS)
        cost = config.monthly_cost(total)
        if cost >= config.monthly_budget * config.budget_alert_fraction:
            add("budget", "warning",
                f"projected monthly cost {cost:.2f} near budget "
                f"{config.monthly_budget:.2f}")
    return alerts
