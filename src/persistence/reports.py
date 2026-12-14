"""Persistence architecture reports (declared data only)."""
from __future__ import annotations


def build_report(kind: str, dashboard: dict) -> dict:
    if kind == "summary":
        return {
            "kind": kind,
            "status": dashboard["status"],
            "declared_data_types": dashboard["declared_data_types"],
            "missing_data_types": dashboard["taxonomy"][
                "missing_data_types"],
            "violations": dashboard["taxonomy"]["violations"],
            "cost_monthly": dashboard["cost_monthly"],
        }
    if kind in dashboard:
        return {"kind": kind, **dashboard[kind]}
    return {"kind": kind, "status": "insufficient data",
            "reason": f"unknown report {kind!r}"}
