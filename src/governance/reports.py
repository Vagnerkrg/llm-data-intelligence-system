"""Governance reports (issue #98)."""
from __future__ import annotations

from .platform import GovernancePlatform


def summary_report(platform: GovernancePlatform) -> dict:
    return {"gate": platform.gate(), "summary": platform.service.summary(),
            "cost": 0.0}


def decisions_report(platform: GovernancePlatform, limit: int = 100) -> dict:
    records = platform.service.decisions()[-max(1, limit):]
    out = []
    for record in records:
        item = record.to_dict()
        item.pop("receipt", None)
        out.append(item)
    return {"decisions": out}
