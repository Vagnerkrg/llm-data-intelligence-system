"""Data governance: ownership, classification, retention, deletion."""
from __future__ import annotations

CLASSIFICATIONS = {"public", "internal", "confidential", "restricted"}
LIFECYCLE = ("create", "active", "access", "modify", "archive",
             "expire", "delete", "audit")


def validate_governance(policies: list[dict]) -> dict:
    problems, warnings = [], []
    for pol in policies:
        domain = pol.get("domain", "?")
        if not pol.get("owner"):
            problems.append(f"{domain}: data owner not defined")
        if pol.get("classification") not in CLASSIFICATIONS:
            problems.append(f"{domain}: classification not defined")
        if pol.get("retention_days") is None:
            warnings.append(f"{domain}: retention not declared")
        if pol.get("deletion") and not pol.get("deletion_audit"):
            problems.append(f"{domain}: deletion must be auditable")
    return {"valid": not problems, "problems": problems,
            "warnings": warnings, "lifecycle": list(LIFECYCLE),
            "domains": [p.get("domain") for p in policies]}
