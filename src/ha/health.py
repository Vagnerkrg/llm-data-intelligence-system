"""Health quorum and availability from declared observations only.

Availability is computed exclusively from observed up/total samples
supplied by the caller. With no samples the result is
"insufficient data" -- never an invented percentage.
"""
from __future__ import annotations


def quorum(healthy: int, total: int) -> dict:
    """Majority quorum: more than half of the replicas healthy."""
    if total <= 0:
        return {"status": "insufficient data", "healthy": healthy,
                "total": total, "quorum": None}
    needed = total // 2 + 1
    return {
        "status": "quorum" if healthy >= needed else "no quorum",
        "healthy": healthy,
        "total": total,
        "needed": needed,
        "quorum": healthy >= needed,
    }


def availability(up_samples: int | None, total_samples: int | None,
                 target: float | None = None) -> dict:
    if not total_samples or up_samples is None or total_samples < 0 \
            or up_samples < 0 or up_samples > total_samples:
        return {"status": "insufficient data", "availability": None,
                "target": target, "meets_target": None}
    value = round(up_samples / total_samples, 6)
    return {
        "status": "measured",
        "availability": value,
        "up_samples": up_samples,
        "total_samples": total_samples,
        "target": target,
        "meets_target": None if target is None else value >= target,
        # Error budget left, as a fraction of samples. Only meaningful
        # against a declared target.
        "error_budget_remaining": None if target is None else round(
            max(0.0, (1.0 - target) - (1.0 - value)), 6),
    }
