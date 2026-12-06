"""Capacity reports (V1.32 #150).

Daily/weekly/monthly windows over stored samples, plus forecast and
scaling-efficiency reports. A window with no measured samples is
"insufficient data", with counts of what exists — never zeros
dressed up as measurements.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from src.capacity.config import CapacityConfig
from src.capacity.forecast import forecast_metric
from src.capacity.planner import plan_capacity
from src.capacity.telemetry import METRIC_NAMES, CapacitySample

REPORT_NAMES = ("daily", "weekly", "monthly", "forecast", "efficiency")
_WINDOWS = {"daily": timedelta(days=1), "weekly": timedelta(days=7),
            "monthly": timedelta(days=30)}


def _parse(ts: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _summarize(samples: list[CapacitySample]) -> dict:
    summary: dict[str, dict] = {}
    for name in METRIC_NAMES:
        values = [
            float(getattr(s, name)) for s in samples if getattr(s, name) is not None
        ]
        if values:
            summary[name] = {
                "points": len(values),
                "average": sum(values) / len(values),
                "maximum": max(values),
                "latest": values[-1],
            }
    return summary


def window_report(
    config: CapacityConfig,
    samples: list[CapacitySample],
    name: str,
    now: datetime | None = None,
) -> dict:
    if name not in _WINDOWS:
        raise ValueError(f"unknown window report: {name}")
    reference = now or datetime.now(timezone.utc)
    cutoff = reference - _WINDOWS[name]
    inside = [
        s for s in samples
        if (_parse(s.timestamp) or reference) >= cutoff
    ]
    if not inside:
        return {
            "report": name,
            "status": "insufficient_data",
            "samples": 0,
            "metrics": {},
        }
    latest = inside[-1]
    plan = plan_capacity(config, latest.requests_per_minute)
    return {
        "report": name,
        "status": "ok",
        "samples": len(inside),
        "metrics": _summarize(inside),
        "plan": plan.to_dict(),
        "monthly_cost_current": config.monthly_cost(config.current_instances),
    }


def forecast_report(config: CapacityConfig, samples: list[CapacitySample]) -> dict:
    demand = forecast_metric(samples, "requests_per_minute")
    plan = plan_capacity(
        config, demand.forecast_24h if demand.status == "ok" else None
    )
    return {
        "report": "forecast",
        "status": demand.status,
        "demand_forecast": demand.to_dict(),
        "plan_24h": plan.to_dict(),
    }


def efficiency_report(
    config: CapacityConfig,
    samples: list[CapacitySample],
    decisions: list[dict],
) -> dict:
    applied = [d for d in decisions if d.get("applied")]
    blocked = [d for d in decisions if d.get("action") == "blocked"]
    if not samples and not decisions:
        return {
            "report": "efficiency",
            "status": "insufficient_data",
            "samples": 0,
            "decisions": 0,
        }
    utils = [
        max(v for v in (s.cpu_percent, s.memory_percent) if v is not None) / 100.0
        for s in samples
        if s.cpu_percent is not None or s.memory_percent is not None
    ]
    return {
        "report": "efficiency",
        "status": "ok",
        "samples": len(samples),
        "decisions": len(decisions),
        "applied_decisions": len(applied),
        "blocked_decisions": len(blocked),
        "average_utilization": (sum(utils) / len(utils)) if utils else None,
        "target_utilization": config.target_utilization,
        "monthly_cost_current": config.monthly_cost(config.current_instances),
        "monthly_budget": config.monthly_budget,
    }


def build_report(
    config: CapacityConfig,
    samples: list[CapacitySample],
    decisions: list[dict],
    name: str,
) -> dict:
    if name in _WINDOWS:
        return window_report(config, samples, name)
    if name == "forecast":
        return forecast_report(config, samples)
    if name == "efficiency":
        return efficiency_report(config, samples, decisions)
    raise ValueError(f"unknown report: {name}")
