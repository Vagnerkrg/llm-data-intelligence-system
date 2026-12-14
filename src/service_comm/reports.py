"""Reports from dashboard data only (no invented numbers)."""
from __future__ import annotations


def build_report(kind: str, dashboard: dict) -> dict:
    if dashboard.get("status") == "insufficient data":
        return {"kind": kind, "status": "insufficient data",
                "summary": "no services declared"}
    return {"kind": kind, "status": dashboard["status"],
            "services": dashboard["services"],
            "policies": dashboard["policies"],
            "public_services": dashboard.get("public", []),
            "alerts": dashboard.get("alerts", []),
            "cost_monthly": dashboard["cost_monthly"]}
