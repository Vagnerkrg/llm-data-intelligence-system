"""HA alert rules over declared metrics. Missing metric = no alert
invented; the rule reports "insufficient data" instead."""
from __future__ import annotations


def evaluate_alerts(metrics: dict) -> list[dict]:
    alerts = []

    def add(rule, status, detail):
        alerts.append({"rule": rule, "status": status, "detail": detail})

    healthy = metrics.get("replicas_healthy")
    total = metrics.get("replicas_total")
    if healthy is None or not total:
        add("replica_health", "insufficient data",
            "replica counts not declared")
    elif healthy == 0:
        add("replica_health", "firing", "no healthy replica")
    elif healthy < total:
        add("replica_health", "firing",
            f"{healthy}/{total} replicas healthy")
    else:
        add("replica_health", "ok", f"{healthy}/{total} replicas healthy")

    zones = metrics.get("zones_healthy")
    if zones is None:
        add("zone_spread", "insufficient data", "zones not declared")
    elif zones < 2:
        add("zone_spread", "firing",
            "healthy replicas in a single zone (single point of failure)")
    else:
        add("zone_spread", "ok", f"healthy replicas in {zones} zones")

    avail = metrics.get("availability")
    target = metrics.get("availability_target")
    if avail is None or target is None:
        add("availability_target", "insufficient data",
            "availability or target not declared")
    elif avail < target:
        add("availability_target", "firing",
            f"availability {avail} below target {target}")
    else:
        add("availability_target", "ok",
            f"availability {avail} meets target {target}")
    return alerts
