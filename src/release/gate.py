"""Honest V1.32 release gate (issue #164).

READY requires, with fresh evidence: every critical module passing
every checklist item, coverage at or above the declared minimum,
and zero open critical blockers. Anything else is NOT READY; when
evidence coverage is too low the reason is "insufficient data"
rather than a guessed verdict.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .catalog import catalog
from .config import CHECKLIST, ReleaseConfig


def _age_days(timestamp: str, now: datetime) -> float | None:
    try:
        ts = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return (now - ts).total_seconds() / 86400.0


def evaluate(config: ReleaseConfig, evidence: list[dict],
             blockers: list[dict], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    latest: dict[tuple[int, str], dict] = {}
    for ev in evidence:
        key = (ev.get("issue"), ev.get("item"))
        if key[1] not in CHECKLIST:
            continue
        if key not in latest or ev.get("timestamp", "") >= latest[key].get("timestamp", ""):
            latest[key] = ev
    modules, total, covered = [], 0, 0
    for mod in catalog():
        items = {}
        for item in CHECKLIST:
            total += 1
            ev = latest.get((mod["issue"], item))
            if ev is None:
                items[item] = "unknown"
                continue
            age = _age_days(ev.get("timestamp", ""), now)
            if age is None or age > config.evidence_max_age_days:
                items[item] = "stale"
                continue
            covered += 1
            items[item] = ev.get("status", "unknown")
        modules.append({**mod, "checklist": items,
                        "passing": all(v == "pass" for v in items.values())})
    coverage = covered / total if total else 0.0
    open_critical = [b for b in blockers
                     if b.get("open", True) and b.get("severity") == "critical"]
    critical_failing = [m["issue"] for m in modules
                        if m["critical"] and not m["passing"]]
    if coverage < config.min_coverage:
        status, reason = "NOT READY", "insufficient data"
    elif critical_failing or open_critical:
        status, reason = "NOT READY", "critical modules or blockers open"
    else:
        status, reason = "READY", "all critical modules evidenced, no blockers"
    return {"version": config.version, "status": status, "reason": reason,
            "coverage": round(coverage, 4),
            "min_coverage": config.min_coverage,
            "critical_failing": critical_failing,
            "open_critical_blockers": len(open_critical),
            "modules": modules, "cost": 0.0}
