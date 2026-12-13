"""Migration planning: versioned, testable, rollback-first.

Plans only. No DDL is executed by this module; applying a migration
requires explicit human approval outside this model.
"""
from __future__ import annotations

PHASES = ("expand", "backfill", "validate", "contract")


def plan_migration(migration: dict) -> dict:
    """Validate a declared migration and return its execution plan."""
    problems = []
    if not migration.get("version"):
        problems.append("migration must be versioned")
    if not migration.get("rollback"):
        problems.append("rollback plan is required before applying")
    if not migration.get("validation"):
        problems.append("validation checks are required")
    steps = migration.get("steps") or []
    phases = [s.get("phase") for s in steps]
    for phase in phases:
        if phase not in PHASES:
            problems.append(f"unknown phase {phase!r}")
    if "contract" in phases and "expand" not in phases:
        problems.append("contract without expand risks downtime/data loss")
    destructive = [s for s in steps if s.get("destructive")]
    approval_required = bool(destructive) or bool(
        migration.get("production"))
    return {
        "version": migration.get("version"),
        "valid": not problems,
        "problems": problems,
        "phases": phases,
        "minimal_downtime": "expand" in phases and "contract" in phases,
        "backfill_strategy": migration.get("backfill_strategy"),
        "rollback": migration.get("rollback"),
        "validation": migration.get("validation"),
        "approval_required": approval_required,
        "executed": False,
        "note": "plan only; applying requires explicit approval",
    }
