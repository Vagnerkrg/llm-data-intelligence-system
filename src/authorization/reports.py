"""Reports for the authorization baseline."""
from __future__ import annotations


def summary_report(platform):
    return platform.summary()


def policies_report(platform):
    return {"policies": [
        {"policy_id": p.policy_id, "effect": p.effect,
         "permissions": sorted(x.name for x in p.permissions),
         "principal_ids": sorted(p.principal_ids),
         "role_names": sorted(p.role_names), "owner_only": p.owner_only}
        for p in platform.policies],
        "summary": platform.summary()}
