"""Database reports (declared data only; honest when empty)."""
from __future__ import annotations

REPORT_NAMES = ("database_health", "storage", "backup", "recovery",
                "data_growth", "cost", "data_governance")


def build_report(platform, name: str) -> dict:
    if name not in REPORT_NAMES:
        return {"report": name, "status": "unknown report",
                "available": list(REPORT_NAMES)}
    dash = platform.dashboard()
    sections = {
        "database_health": dash["health"],
        "storage": {"storage_pct": dash["health"]["storage_pct"],
                    "catalog": dash["catalog"]},
        "backup": {"backup_age_hours":
                   dash["health"]["backup_age_hours"]},
        "recovery": {"rpo_hours": dash["health"]["rpo_hours"],
                     "rto_hours": dash["health"]["rto_hours"]},
        "data_growth": dash["growth"],
        "cost": {"cost_monthly": dash["health"]["cost_monthly"],
                 "note": "local containers cost 0.0; managed prices "
                         "only when declared"},
        "data_governance": dash["governance"],
    }
    return {"report": name, "data": sections[name]}
