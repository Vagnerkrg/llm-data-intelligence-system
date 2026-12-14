"""Cardinality estimation and budgets (declared label sizes only)."""
from __future__ import annotations


def estimate_series(signal: dict) -> int | None:
    """Series estimate = product of declared label cardinalities.

    Returns None when any label lacks a declared cardinality:
    unknown is reported as such, never guessed.
    """
    labels = signal.get("labels") or {}
    total = 1
    for cardinality in labels.values():
        if not isinstance(cardinality, int) or cardinality < 1:
            return None
        total *= cardinality
    return total


def assess_cardinality(signals: list[dict],
                       max_per_metric: int | None,
                       max_total: int | None) -> dict:
    metrics = [s for s in signals if s.get("kind") == "metric"]
    if not metrics:
        return {"status": "insufficient data",
                "detail": "no metrics declared"}
    per_metric = {}
    unknown = []
    for metric in metrics:
        estimate = estimate_series(metric)
        per_metric[metric.get("name")] = estimate
        if estimate is None:
            unknown.append(metric.get("name"))
    known_total = sum(v for v in per_metric.values() if v is not None)
    issues = []
    if max_per_metric is not None:
        for name, estimate in per_metric.items():
            if estimate is not None and estimate > max_per_metric:
                issues.append(f"{name}: {estimate} series exceeds "
                              f"budget {max_per_metric}")
    if max_total is not None and not unknown and known_total > max_total:
        issues.append(f"total {known_total} series exceeds budget "
                      f"{max_total}")
    if unknown:
        status = "insufficient data"
    elif issues:
        status = "over budget"
    elif max_per_metric is None and max_total is None:
        status = "insufficient data"
        issues.append("no cardinality budget declared")
    else:
        status = "ok"
    return {"status": status, "per_metric": per_metric,
            "known_total_series": known_total,
            "unknown_metrics": unknown, "issues": issues}
