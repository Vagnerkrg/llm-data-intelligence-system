"""Graceful degradation levels from the healthy-replica ratio.

Recommendation-only: it names which optional work to shed first so
the core path keeps serving. It does not change any runtime flag.
"""
from __future__ import annotations

LEVELS = [
    # (min healthy ratio, level, shed)
    (1.0, "normal", []),
    (0.5, "degraded", ["background jobs", "non-essential enrichment",
                       "verbose logging"]),
    (0.0, "critical", ["background jobs", "non-essential enrichment",
                       "verbose logging", "optional read paths",
                       "serve cached/stale answers where acceptable"]),
]


def degradation_level(healthy: int, total: int) -> dict:
    if total <= 0:
        return {"status": "insufficient data", "level": None, "shed": []}
    if healthy <= 0:
        return {"status": "down", "level": "down", "healthy_ratio": 0.0,
                "shed": ["everything: no healthy replica to serve"]}
    ratio = round(healthy / total, 4)
    for minimum, level, shed in LEVELS:
        if ratio >= minimum:
            return {"status": "assessed", "level": level,
                    "healthy_ratio": ratio, "shed": list(shed),
                    "executes": False}
    raise AssertionError("unreachable")  # pragma: no cover
