"""Recovery metrics from recorded events only.

Success rates need recorded attempts; RPO needs a declared target
and a last successful backup; RTO needs a measured drill. Missing
inputs return "insufficient data" instead of invented numbers.
"""
from __future__ import annotations

from datetime import datetime, timezone


def _rate(events: list[dict]) -> dict:
    if not events:
        return {"status": "insufficient data", "attempts": 0, "rate": None}
    ok = sum(1 for e in events if e.get("result") == "success")
    return {"status": "measured", "attempts": len(events),
            "successes": ok, "rate": round(ok / len(events), 4)}


def compute_metrics(events: list[dict], rpo_target_hours=None,
                    rto_target_hours=None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    backups = [e for e in events if e.get("kind") == "backup"]
    restores = [e for e in events if e.get("kind") == "restore"]
    drills = [e for e in events if e.get("kind") == "drill"]
    last_ok = None
    for e in backups:
        if e.get("result") == "success" and e.get("created_at"):
            ts = datetime.fromisoformat(e["created_at"])
            last_ok = ts if last_ok is None or ts > last_ok else last_ok
    if last_ok is None:
        rpo = {"status": "insufficient data",
               "reason": "no successful backup recorded",
               "target_hours": rpo_target_hours, "backup_age_hours": None}
    else:
        age = (now - last_ok).total_seconds() / 3600
        rpo = {"status": "measured", "target_hours": rpo_target_hours,
               "backup_age_hours": round(age, 3),
               "within_target": (age <= rpo_target_hours
                                 if rpo_target_hours is not None else None),
               "last_successful_backup": last_ok.isoformat()}
    durations = [e["duration_seconds"] for e in drills
                 if e.get("result") == "success"
                 and isinstance(e.get("duration_seconds"), (int, float))]
    if not durations:
        rto = {"status": "insufficient data",
               "reason": "no successful recovery drill measured",
               "target_hours": rto_target_hours, "measured_hours": None}
    else:
        measured = max(durations) / 3600
        rto = {"status": "measured", "target_hours": rto_target_hours,
               "measured_hours": round(measured, 3),
               "within_target": (measured <= rto_target_hours
                                 if rto_target_hours is not None else None),
               "drills_measured": len(durations)}
    return {"backup_success": _rate(backups),
            "restore_success": _rate(restores),
            "drill_success": _rate(drills),
            "rpo": rpo, "rto": rto, "cost": 0.0}
