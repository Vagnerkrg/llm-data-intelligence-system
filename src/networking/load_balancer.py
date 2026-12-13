"""Load-balancer model: health-aware backend selection.

Recommendation-only: this module models which backend *would* receive
traffic; it opens no sockets and moves no real traffic.
"""
from __future__ import annotations


def select_backend(backends: list[dict], strategy: str = "least-connections") -> dict:
    """Pick a healthy backend from declared health/connection inputs."""
    if not backends:
        return {"status": "insufficient data",
                "reason": "no backends declared", "selected": None}
    healthy = [b for b in backends if b.get("healthy") is True]
    unknown = [b.get("name") for b in backends if b.get("healthy") is None]
    if not healthy:
        return {"status": "no healthy backend", "selected": None,
                "unknown_health": unknown,
                "rule": "unhealthy backends never receive traffic"}
    if strategy == "round-robin":
        chosen = healthy[0]
    else:  # least-connections; missing counts sort last, never invented
        chosen = min(healthy,
                     key=lambda b: (b.get("connections") is None,
                                    b.get("connections") or 0))
    return {"status": "ok", "selected": chosen.get("name"),
            "strategy": strategy,
            "healthy": [b.get("name") for b in healthy],
            "unknown_health": unknown}
