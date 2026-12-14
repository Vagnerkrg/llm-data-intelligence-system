"""Conceptual partitioning assessment (issue #134).

Strategy/key are declared design; hot-partition risk is computed
only from declared distribution samples, never invented.
"""
from __future__ import annotations

STRATEGIES = ["hash", "range", "time", "tenant", "none"]


def assess_partitioning(profile: dict) -> dict:
    data_type = profile.get("data_type")
    part = profile.get("partitioning") or {}
    strategy = part.get("strategy")
    if strategy is None:
        return {"data_type": data_type, "status": "insufficient data",
                "reason": "partitioning strategy not declared"}
    if strategy not in STRATEGIES:
        return {"data_type": data_type, "status": "violations",
                "reason": f"unknown strategy {strategy!r}"}
    if strategy != "none" and not part.get("key"):
        return {"data_type": data_type, "status": "violations",
                "reason": "partitioning key required"}
    samples = part.get("distribution")  # declared {partition: count}
    if not samples:
        return {"data_type": data_type, "status": "ok",
                "strategy": strategy, "key": part.get("key"),
                "hot_partition": "insufficient data"}
    total = sum(samples.values())
    if total <= 0:
        return {"data_type": data_type, "status": "insufficient data",
                "reason": "declared distribution is empty"}
    hottest, count = max(samples.items(), key=lambda kv: kv[1])
    share = count / total
    return {
        "data_type": data_type,
        "status": "violations" if share > 0.5 else "ok",
        "strategy": strategy, "key": part.get("key"),
        "hot_partition": {"partition": hottest, "share": round(share, 4)},
    }
