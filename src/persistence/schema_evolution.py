"""Schema evolution compatibility (issue #134).

Compares declared field sets: additive changes are compatible;
removal, rename or type change are breaking and require a major
version plus a declared transition plan. Migration execution and
DDL planning belong to #157; nothing is executed here.
"""
from __future__ import annotations


def _major(version) -> int | None:
    try:
        return int(str(version).split(".")[0])
    except (ValueError, AttributeError):
        return None


def check_evolution(old: dict, new: dict) -> dict:
    """old/new: {"version": "1.2.0", "fields": {"name": "type", ...}}"""
    old_fields = old.get("fields") or {}
    new_fields = new.get("fields") or {}
    if not old_fields or not new_fields:
        return {"status": "insufficient data",
                "reason": "declared field sets required"}
    added = sorted(set(new_fields) - set(old_fields))
    removed = sorted(set(old_fields) - set(new_fields))
    retyped = sorted(f for f in set(old_fields) & set(new_fields)
                     if old_fields[f] != new_fields[f])
    breaking = bool(removed or retyped)
    old_major, new_major = _major(old.get("version")), _major(
        new.get("version"))
    violations = []
    if breaking and (old_major is None or new_major is None
                     or new_major <= old_major):
        violations.append(
            "breaking schema change requires a major version bump")
    if breaking and not new.get("transition_plan"):
        violations.append(
            "breaking schema change requires a declared "
            "transition_plan (dual-write/backfill/contract)")
    return {
        "status": "violations" if violations else "ok",
        "compatible": not breaking,
        "added": added, "removed": removed, "retyped": retyped,
        "violations": violations,
    }
