"""Evidence evaluation and readiness gates (V1.32 #163).

Honest by construction: no evidence -> "unknown"; stale evidence
-> "stale"; a verdict below the coverage threshold is
"insufficient data", never "ready".
"""
from __future__ import annotations

from datetime import datetime, timezone

from src.readiness.config import ReadinessConfig
from src.readiness.models import DEFAULT_CHECKS


def _parse(ts: str):
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def evaluate(config: ReadinessConfig, evidence: list, waivers: list,
             environment: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    latest: dict = {}
    for ev in evidence:
        if ev.get("environment") != environment:
            continue
        prev = latest.get(ev["check_id"])
        if prev is None or str(ev.get("timestamp", "")) >= str(prev.get("timestamp", "")):
            latest[ev["check_id"]] = ev
    active_waivers = {}
    for w in waivers:
        if w.get("environment") != environment:
            continue
        exp = _parse(w.get("expires_at", ""))
        if exp is None or exp <= now:
            continue  # expired/invalid waiver never counts
        if config.waiver_requires_approval and not w.get("approved"):
            continue
        active_waivers[w["check_id"]] = w

    checks = []
    for check_id, category, severity, description in DEFAULT_CHECKS:
        ev = latest.get(check_id)
        status, detail = "unknown", "insufficient data: no evidence"
        if ev is not None:
            ts = _parse(ev.get("timestamp", ""))
            age_days = None if ts is None else (now - ts).total_seconds() / 86400
            if age_days is None or age_days > config.evidence_max_age_days:
                status, detail = "stale", "evidence older than max age"
            elif ev.get("status") in ("pass", "fail"):
                status, detail = ev["status"], ev.get("detail", "")
        waived = status != "pass" and check_id in active_waivers
        checks.append({
            "check_id": check_id, "category": category,
            "severity": severity, "description": description,
            "status": "waived" if waived else status,
            "detail": detail,
            "source": (ev or {}).get("source", ""),
        })

    total = len(checks)
    known = [c for c in checks if c["status"] in ("pass", "fail", "waived")]
    coverage = round(len(known) / total, 4) if total else 0.0
    blockers_open = [c for c in checks if c["severity"] == "blocker"
                     and c["status"] not in ("pass", "waived")]
    majors_open = [c for c in checks if c["severity"] == "major"
                   and c["status"] not in ("pass", "waived")]
    passed = [c for c in checks if c["status"] in ("pass", "waived")]

    if coverage < config.min_coverage:
        verdict = "insufficient data"
    elif blockers_open:
        verdict = "not_ready"
    elif majors_open and not (environment == "staging"
                              and config.staging_allow_open_majors):
        verdict = "not_ready"
    else:
        verdict = "ready"

    by_category: dict = {}
    for c in checks:
        slot = by_category.setdefault(c["category"],
                                      {"pass": 0, "fail": 0, "unknown": 0,
                                       "stale": 0, "waived": 0})
        slot[c["status"]] = slot.get(c["status"], 0) + 1
    return {
        "environment": environment,
        "verdict": verdict,
        "coverage": coverage,
        "checks_total": total,
        "checks_passed": len(passed),
        "blockers_open": [c["check_id"] for c in blockers_open],
        "majors_open": [c["check_id"] for c in majors_open],
        "by_category": by_category,
        "checks": checks,
        "cost": 0.0,
    }
