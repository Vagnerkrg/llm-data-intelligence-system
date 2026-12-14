"""Retention, archival and deletion lifecycle (issue #134).

Declared retention only: unknown retention is reported as such,
never assumed. Deletion is planned, never executed here; legal
hold blocks deletion and critical/sensitive deletion needs
explicit human approval.
"""
from __future__ import annotations


def lifecycle_plan(profile: dict) -> dict:
    data_type = profile.get("data_type")
    retention = profile.get("retention_days")
    archive_after = profile.get("archive_after_days")
    if retention is None:
        return {"data_type": data_type, "status": "insufficient data",
                "reason": "retention_days not declared"}
    if retention < 0:
        return {"data_type": data_type, "status": "violations",
                "reason": "retention_days must be >= 0"}
    if archive_after is not None and archive_after >= retention:
        return {"data_type": data_type, "status": "violations",
                "reason": "archive_after_days must be < retention_days"}
    steps = [{"stage": "hot", "until_day": archive_after or retention}]
    if archive_after is not None:
        steps.append({"stage": "archive", "from_day": archive_after,
                      "until_day": retention})
    needs_approval = bool(profile.get("critical")) or profile.get(
        "sensitivity") in ("confidential", "restricted")
    deletion = {
        "stage": "delete", "after_day": retention,
        "legal_hold_blocks": True,
        "approval_required": needs_approval,
        "executed": False,
    }
    if profile.get("legal_hold"):
        deletion["blocked_by_legal_hold"] = True
    steps.append(deletion)
    return {"data_type": data_type, "status": "ok", "steps": steps}


def assess_retention(profiles: list) -> dict:
    if not profiles:
        return {"status": "insufficient data", "plans": []}
    plans = [lifecycle_plan(p) for p in profiles]
    if any(p["status"] == "violations" for p in plans):
        status = "violations"
    elif any(p["status"] == "insufficient data" for p in plans):
        status = "insufficient data"
    else:
        status = "ok"
    return {"status": status, "plans": plans}
