"""Declared health/growth/cost evaluation. None = not measured."""
from __future__ import annotations


def _pct(used, capacity):
    if used is None or not capacity:
        return None
    return round(100.0 * used / capacity, 2)


def evaluate_health(sample: dict, config) -> dict:
    if not sample:
        return {"status": "insufficient data", "alerts": [],
                "storage_pct": None, "connection_pct": None,
                "backup_age_hours": None,
                "replication_lag_seconds": "insufficient data",
                "cost_monthly": None, "rpo_hours": config.rpo_hours,
                "rto_hours": config.rto_hours}
    storage_pct = _pct(sample.get("storage_used"),
                       sample.get("storage_capacity"))
    conn_pct = _pct(sample.get("connections_used"),
                    sample.get("connections_capacity"))
    alerts = []
    if storage_pct is not None and storage_pct >= config.storage_warn_pct:
        alerts.append("storage saturation")
    if conn_pct is not None and conn_pct >= config.connection_warn_pct:
        alerts.append("connection saturation")
    backup_age = sample.get("backup_age_hours")
    if (backup_age is not None and config.backup_max_age_hours is not None
            and backup_age > config.backup_max_age_hours):
        alerts.append("backup too old")
    cost = sample.get("cost_monthly")
    if (cost is not None and config.monthly_budget is not None
            and cost > config.monthly_budget):
        alerts.append("budget exceeded")
    if sample.get("replication_lag_seconds") is None:
        replication = "insufficient data"
    else:
        replication = sample["replication_lag_seconds"]
    return {
        "status": "alert" if alerts else "ok",
        "alerts": alerts,
        "storage_pct": storage_pct,
        "connection_pct": conn_pct,
        "backup_age_hours": backup_age,
        "replication_lag_seconds": replication,
        "cost_monthly": cost,
        "rpo_hours": config.rpo_hours,
        "rto_hours": config.rto_hours,
    }


def growth(samples: list[dict], field: str) -> dict:
    values = [s[field] for s in samples if s.get(field) is not None]
    if len(values) < 2:
        return {"field": field, "status": "insufficient data",
                "delta": None}
    return {"field": field, "status": "ok",
            "delta": round(values[-1] - values[0], 4),
            "samples": len(values)}
