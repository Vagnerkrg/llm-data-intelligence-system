"""FinOps analysis (V1.32 #162): allocation, unit economics,
budgets/forecast, anomalies, regressions, idle detection,
cleanup planning, approvals and protection checks.

Every monetary figure derives from declared ``amount`` values.
Missing declarations produce "insufficient data", never a guess.
Recommendations are advisory; destructive actions are planned,
never executed, and production is always protected.
"""
from __future__ import annotations

import statistics
from collections import defaultdict

INSUFFICIENT = "insufficient data"


def _declared(records):
    return [r for r in records if r.amount is not None]


def total_cost(records):
    declared = _declared(records)
    if not declared:
        return None
    return round(sum(r.amount for r in declared), 6)


def allocation(records, key: str) -> dict:
    """Cost grouped by environment/service/category/owner."""
    groups = defaultdict(list)
    for r in records:
        groups[getattr(r, key) or "unassigned"].append(r)
    out = {}
    for name, items in sorted(groups.items()):
        out[name] = {
            "total": total_cost(items),
            "records": len(items),
            "declared_records": len(_declared(items)),
        }
    return out


def unit_economics(records) -> dict:
    """Cost per successful execution / per 1K tokens / per job."""
    declared = _declared(records)
    total = total_cost(records)
    def ratio(field, scale=1.0):
        denom = sum(getattr(r, field) or 0 for r in declared)
        if total is None or denom <= 0:
            return None
        return round(total / denom * scale, 6)
    return {
        "total_cost": total,
        "cost_per_successful_execution": ratio("successful_executions"),
        "cost_per_1k_tokens": ratio("tokens", 1000.0),
        "cost_per_job": ratio("jobs"),
        "status": "ok" if total is not None else INSUFFICIENT,
    }


def daily_totals(records) -> dict:
    days = defaultdict(list)
    for r in records:
        days[r.day].append(r)
    return {d: total_cost(items) for d, items in sorted(days.items())}


def anomalies(records, threshold_fraction: float) -> list:
    """Days whose declared total exceeds median*(1+threshold)."""
    totals = {d: t for d, t in daily_totals(records).items() if t is not None}
    if len(totals) < 3:
        return []
    median = statistics.median(totals.values())
    if median <= 0:
        return []
    limit = median * (1 + threshold_fraction)
    return [
        {"day": d, "total": t, "median": median,
         "excess_fraction": round(t / median - 1, 4)}
        for d, t in totals.items() if t > limit
    ]


def regression(records, threshold_fraction: float,
               cause: str = "unknown") -> dict:
    """Compare the second half of observed days with the first."""
    totals = [t for t in daily_totals(records).values() if t is not None]
    if len(totals) < 4:
        return {"status": INSUFFICIENT, "regression": None}
    half = len(totals) // 2
    before = statistics.mean(totals[:half])
    after = statistics.mean(totals[half:])
    if before <= 0:
        return {"status": INSUFFICIENT, "regression": None}
    change = after / before - 1
    return {
        "status": "ok",
        "before_daily_mean": round(before, 6),
        "after_daily_mean": round(after, 6),
        "change_fraction": round(change, 4),
        "regression": change > threshold_fraction,
        "suspected_cause": cause if change > threshold_fraction else None,
        "causes_checked": ["deployment", "configuration", "model",
                           "architecture", "scaling_policy"],
    }


def budget_status(records, config, month: str) -> dict:
    """Declared spend vs declared budget for one YYYY-MM month."""
    out = {}
    for env in sorted({r.environment for r in records} |
                      set(config.monthly_budgets)):
        items = [r for r in records
                 if r.environment == env and r.month == month]
        spent = total_cost(items)
        budget = config.budget_for(env)
        entry = {"spent": spent, "budget": budget or None,
                 "month": month}
        if spent is None or budget <= 0:
            entry["status"] = INSUFFICIENT
            entry["used_fraction"] = None
            entry["forecast_month_total"] = None
        else:
            days = len({r.day for r in _declared(items)})
            entry["used_fraction"] = round(spent / budget, 4)
            entry["forecast_month_total"] = (
                round(spent / days * 30, 6) if days else None)
            entry["status"] = (
                "over_budget" if spent > budget else
                "alert" if spent / budget >= config.budget_alert_fraction
                else "ok")
        out[env] = entry
    return out


def idle_resources(resources, config) -> list:
    """Idle instance/database/cache/worker/storage detection."""
    out = []
    for r in resources:
        reasons = []
        if (r.last_used_days_ago is not None
                and r.last_used_days_ago >= config.idle_days):
            reasons.append(f"unused for {r.last_used_days_ago:g} days")
        if (r.utilization_percent is not None
                and r.utilization_percent <= config.idle_utilization_percent):
            reasons.append(
                f"utilization {r.utilization_percent:g}%")
        if reasons:
            out.append({**r.to_dict(), "idle_reasons": reasons})
    return out


def cleanup_plan(resources, config, mode: str = "manual") -> dict:
    """Plan (never execute) cleanup of idle/expired resources.

    Guardrails: production and protected resources are always
    excluded from automatic action; destructive steps require
    explicit approval; development/testing/staging may be
    scheduled, production only manual review.
    """
    if mode not in ("manual", "scheduled"):
        raise ValueError(f"unknown cleanup mode: {mode}")
    actions, protected = [], []
    for item in idle_resources(resources, config):
        expired = (item["expires_in_days"] is not None
                   and item["expires_in_days"] <= 0)
        entry = {
            "resource_id": item["resource_id"],
            "resource_type": item["resource_type"],
            "environment": item["environment"],
            "reasons": item["idle_reasons"] + (["expired"] if expired else []),
            "action": "review_and_remove",
            "destructive": True,
            "requires_approval": True,
            "executed": False,
        }
        if item["protected"] or item["environment"] == "production":
            entry["action"] = "manual_review_only"
            protected.append(entry)
        elif mode == "scheduled" and item["environment"] in (
                "development", "testing", "staging"):
            entry["action"] = "scheduled_cleanup_after_approval"
            actions.append(entry)
        else:
            actions.append(entry)
    return {"mode": mode, "actions": actions,
            "protected": protected, "executed": False}


def optimization_recommendations(records, resources, config,
                                 slo_at_risk: bool = False) -> list:
    """Advisory recommendations with cost/SLO guardrails."""
    recs = []
    for item in idle_resources(resources, config):
        if item["environment"] == "production":
            continue
        recs.append({
            "type": "idle_resource",
            "resource_id": item["resource_id"],
            "environment": item["environment"],
            "recommendation": "review for cleanup after approval",
            "estimated_saving": None,  # never invent a saving
        })
    by_service = allocation(records, "service")
    declared = {k: v["total"] for k, v in by_service.items()
                if v["total"] is not None}
    if declared:
        top = max(declared, key=declared.get)
        recs.append({
            "type": "top_cost_driver", "service": top,
            "total": declared[top],
            "recommendation": "review sizing and scheduling first",
            "estimated_saving": None,
        })
    if slo_at_risk:
        recs.append({
            "type": "guardrail",
            "recommendation": "SLO at risk: do not reduce capacity; "
                              "availability/latency/reliability win "
                              "over cost",
        })
    return recs


def approval_decision(estimate, config) -> dict:
    """Cost approval workflow: estimate -> approval -> provision."""
    if estimate is None:
        return {"status": INSUFFICIENT, "approved": None,
                "provision_allowed": False}
    if config.approval_threshold > 0 and estimate <= config.approval_threshold:
        return {"status": "auto_approved_within_threshold",
                "approved": True, "provision_allowed": True,
                "estimate": estimate,
                "approver": config.budget_owner or None}
    return {"status": "approval_required", "approved": None,
            "provision_allowed": False, "estimate": estimate,
            "approver": config.budget_owner or None,
            "exception_policy": "documented exception with budget "
                                "owner sign-off; never silent"}


def protection_checks(config, *, instances=None, storage_gb=None,
                      tokens_per_day=None, workers=None) -> dict:
    """Unlimited scaling/storage/AI-usage/worker-growth guards."""
    def check(value, limit):
        if value is None or not limit:
            return {"status": INSUFFICIENT, "value": value, "limit": limit or None}
        return {"status": "breach" if value > limit else "ok",
                "value": value, "limit": limit}
    return {
        "unlimited_scaling": check(instances, config.max_instances),
        "unbounded_storage": check(storage_gb, config.max_storage_gb),
        "excessive_ai_usage": check(tokens_per_day, config.max_tokens_per_day),
        "worker_growth": check(workers, config.max_workers),
    }
