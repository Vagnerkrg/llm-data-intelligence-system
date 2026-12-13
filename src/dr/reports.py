"""DR reports built only from recorded events."""
from __future__ import annotations

REPORT_NAMES = ("daily_backup", "weekly_recovery", "monthly_dr",
                "dr_test", "business_continuity")


def build_report(name: str, dashboard: dict, events: list[dict]) -> dict:
    if name not in REPORT_NAMES:
        return {"status": "failed", "reason": f"unknown report: {name}",
                "reports": list(REPORT_NAMES)}
    if not events:
        return {"report": name, "status": "insufficient data",
                "reason": "no DR events recorded yet", "dashboard": dashboard}
    return {"report": name, "status": "generated",
            "events_considered": len(events), "dashboard": dashboard}
