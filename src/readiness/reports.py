"""Readiness reports (V1.32 #163)."""
from __future__ import annotations

REPORT_NAMES = ("summary", "blockers", "stale", "by_category", "checklist")


def build_report(name: str, evaluation: dict) -> dict:
    if name == "summary":
        return {k: evaluation[k] for k in
                ("environment", "verdict", "coverage", "checks_total",
                 "checks_passed", "blockers_open", "majors_open", "cost")}
    if name == "blockers":
        return {"environment": evaluation["environment"],
                "blockers_open": evaluation["blockers_open"],
                "majors_open": evaluation["majors_open"]}
    if name == "stale":
        return {"environment": evaluation["environment"],
                "stale": [c["check_id"] for c in evaluation["checks"]
                          if c["status"] == "stale"],
                "unknown": [c["check_id"] for c in evaluation["checks"]
                            if c["status"] == "unknown"]}
    if name == "by_category":
        return {"environment": evaluation["environment"],
                "by_category": evaluation["by_category"]}
    if name == "checklist":
        return {"environment": evaluation["environment"],
                "checks": evaluation["checks"]}
    return {"error": "unknown report", "available": list(REPORT_NAMES)}
