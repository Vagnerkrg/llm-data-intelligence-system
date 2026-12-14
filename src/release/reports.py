"""Release reports (V1.32 #164)."""
from __future__ import annotations

REPORT_NAMES = ("summary", "checklist", "blockers", "rollout", "notes")


def build_report(name: str, platform) -> dict:
    if name == "summary":
        ev = platform.evaluate()
        return {"version": ev["version"], "status": ev["status"],
                "reason": ev["reason"], "coverage": ev["coverage"],
                "critical_failing": ev["critical_failing"],
                "open_critical_blockers": ev["open_critical_blockers"],
                "cost": 0.0}
    if name == "checklist":
        return {"modules": platform.evaluate()["modules"], "cost": 0.0}
    if name == "blockers":
        return {"blockers": platform.blockers(), "cost": 0.0}
    if name == "rollout":
        return platform.rollout_plan()
    if name == "notes":
        return {"markdown": platform.release_notes(), "cost": 0.0}
    return {"error": f"unknown report: {name}",
            "available": list(REPORT_NAMES)}
