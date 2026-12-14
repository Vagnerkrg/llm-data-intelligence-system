"""Reports built only from declared references."""
from __future__ import annotations

def build_report(kind, platform, now=None):
    if kind == "summary":
        return platform.dashboard(now)
    if kind == "inventory":
        return {"references": [platform.evaluate(r, now) for r in
                               platform.references.values()],
                "missing_expected": platform.missing_expected(),
                "cost": 0.0}
    if kind == "rotation":
        return {"plans": [platform.rotation_plan(
                    {"environment": r.environment, "name": r.name}, now)
                    for r in platform.references.values()],
                "cost": 0.0}
    if kind == "expiry":
        items = [platform.evaluate(r, now)
                 for r in platform.references.values()]
        return {"expiring_or_overdue": [
                    i for i in items if i["status"] != "ok"],
                "cost": 0.0}
    raise ValueError(f"unknown report kind: {kind}")
