"""Incident communication templates per audience.

Templates only format operator-supplied facts. Unknown facts render
as "under investigation" -- the module never invents an ETA or cause.
"""
from __future__ import annotations

from src.bc.config import AUDIENCES

_TEMPLATES = {
    "internal": ("[INCIDENT {severity}] {summary}\n"
                 "Functions affected: {functions}\n"
                 "Lead: {lead}. Next update in {interval}."),
    "customers": ("We are aware of an issue affecting {functions}. "
                  "{summary} Next update in {interval}."),
    "public": ("Service status: {summary} "
               "Affected: {functions}. Next update in {interval}."),
}


def draft_update(audience: str, severity: str, summary: str,
                 functions: list[str], lead: str = "",
                 update_interval_minutes: float | None = None) -> dict:
    if audience not in AUDIENCES:
        return {"status": "failed", "reason": f"unknown audience: {audience}",
                "audiences": list(AUDIENCES)}
    interval = (f"{update_interval_minutes:g} minutes"
                if update_interval_minutes else "insufficient data")
    text = _TEMPLATES[audience].format(
        severity=severity.upper(),
        summary=summary or "under investigation",
        functions=", ".join(functions) if functions else "insufficient data",
        lead=lead or "unassigned",
        interval=interval)
    return {"status": "draft", "audience": audience, "text": text,
            "requires_human_approval": True}
