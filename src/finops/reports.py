"""FinOps reports (V1.32 #162)."""
from __future__ import annotations

from src.finops import analysis

REPORT_NAMES = (
    "daily_cost", "monthly_cost", "cost_by_service",
    "cost_by_environment", "ai_cost", "optimization",
    "cost_anomaly", "budget", "unit_economics", "cleanup",
)

REVIEW_CADENCE = {
    "weekly_operational_review": "idle resources, anomalies, "
                                 "top cost drivers",
    "monthly_cost_review": "budget vs actual, forecast, unit "
                           "economics, optimization backlog",
}


def build_report(name, records, resources, config, month=None):
    if name == "daily_cost":
        return {"report": name, "daily_totals": analysis.daily_totals(records)}
    if name == "monthly_cost":
        months = {}
        for r in records:
            months.setdefault(r.month, []).append(r)
        return {"report": name, "monthly_totals": {
            m: analysis.total_cost(items)
            for m, items in sorted(months.items())}}
    if name == "cost_by_service":
        return {"report": name,
                "by_service": analysis.allocation(records, "service")}
    if name == "cost_by_environment":
        return {"report": name,
                "by_environment": analysis.allocation(records, "environment")}
    if name == "ai_cost":
        ai = [r for r in records if r.category == "ai"]
        return {"report": name, "total": analysis.total_cost(ai),
                "unit_economics": analysis.unit_economics(ai),
                "by_service": analysis.allocation(ai, "service")}
    if name == "optimization":
        return {"report": name, "recommendations":
                analysis.optimization_recommendations(
                    records, resources, config)}
    if name == "cost_anomaly":
        return {"report": name,
                "anomalies": analysis.anomalies(
                    records, config.anomaly_threshold_fraction),
                "regression": analysis.regression(
                    records, config.regression_threshold_fraction)}
    if name == "budget":
        months = sorted({r.month for r in records})
        target = month or (months[-1] if months else "")
        return {"report": name, "month": target or None,
                "budgets": analysis.budget_status(records, config, target)}
    if name == "unit_economics":
        return {"report": name,
                "unit_economics": analysis.unit_economics(records)}
    if name == "cleanup":
        return {"report": name,
                "manual": analysis.cleanup_plan(resources, config, "manual"),
                "scheduled": analysis.cleanup_plan(
                    resources, config, "scheduled")}
    raise ValueError(f"unknown finops report: {name}")
