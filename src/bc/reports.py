"""BC reports: plan summary from declared inputs only."""
from __future__ import annotations

from src.bc.platform import BusinessContinuityPlatform

REPORT_NAMES = ("plan", "dashboard", "metrics")


def build_report(platform: BusinessContinuityPlatform, name: str,
                 functions: list[dict] | None = None,
                 dependencies: list[dict] | None = None,
                 assignments: dict | None = None) -> dict:
    if name == "dashboard":
        return platform.dashboard()
    if name == "metrics":
        return platform.metrics()
    if name == "plan":
        return {
            "impact": platform.impact(functions or []),
            "dependencies": platform.dependencies(dependencies or []),
            "roles": platform.roles(assignments or {}),
            "dashboard": platform.dashboard(),
            "note": "Backup/restore/drills: see disaster recovery (#152).",
        }
    return {"status": "failed", "reason": f"unknown report: {name}",
            "reports": list(REPORT_NAMES)}
