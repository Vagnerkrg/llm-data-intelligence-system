"""Correlation policy: log <-> trace <-> metric linking."""
from __future__ import annotations

PROPAGATION = {"w3c_traceparent", "b3"}


def assess_correlation(signals: list[dict], pipeline: dict) -> dict:
    if not signals:
        return {"status": "insufficient data",
                "detail": "no signals declared"}
    issues = []
    propagation = (pipeline or {}).get("propagation")
    if propagation not in PROPAGATION:
        issues.append("context propagation format must be declared: "
                      f"{sorted(PROPAGATION)}")
    kinds = {s.get("kind") for s in signals}
    if "log" in kinds and "trace" in kinds:
        linked = any(
            "trace_id" in set(s.get("fields") or [])
            for s in signals if s.get("kind") == "log")
        if not linked:
            issues.append("logs and traces declared but no log carries "
                          "trace_id: signals cannot be correlated")
    for signal in signals:
        if signal.get("kind") == "metric":
            labels = set(signal.get("labels") or {})
            if "trace_id" in labels or "request_id" in labels:
                issues.append(f"{signal.get('name')}: correlation ids "
                              "are exemplars, never metric labels")
    return {"status": "ok" if not issues else "violations",
            "propagation": propagation, "issues": issues}
