"""Retention policy per signal (declared days; deletion planned)."""
from __future__ import annotations

# Suggested ceilings are policy, not measurements: keeping raw
# telemetry longer than this needs an explicit justification.
CEILINGS_DAYS = {"log": 90, "metric": 400, "trace": 30}


def assess_retention(signals: list[dict]) -> dict:
    if not signals:
        return {"status": "insufficient data",
                "detail": "no signals declared"}
    issues = []
    declared = {}
    for signal in signals:
        days = signal.get("retention_days")
        declared[signal.get("name")] = days
        if days is None:
            issues.append(f"{signal.get('name')}: retention_days not "
                          "declared (keep-forever is not a policy)")
            continue
        ceiling = CEILINGS_DAYS.get(signal.get("kind"))
        if ceiling and days > ceiling \
                and not signal.get("retention_justification"):
            issues.append(f"{signal.get('name')}: retention {days}d "
                          f"exceeds ceiling {ceiling}d without "
                          "justification")
        if signal.get("legal_hold") and signal.get("auto_delete"):
            issues.append(f"{signal.get('name')}: legal hold conflicts "
                          "with auto_delete")
    return {"status": "ok" if not issues else "violations",
            "declared_days": declared,
            "deletion": "planned only; nothing is deleted by this module",
            "issues": issues}
