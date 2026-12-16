"""Declared authorization baseline platform with a fail-closed gate."""
from __future__ import annotations

from datetime import datetime, timezone

from .config import DISCLAIMER, RESOURCE_FAMILIES, AuthorizationConfig
from .models import Permission, Policy, reject_secret_fields
from .store import JsonlStore


def _parse_policy(payload: dict) -> Policy:
    reject_secret_fields(payload)
    permissions = frozenset(
        Permission(*str(name).split(":", 1))
        for name in payload.get("permissions", []))
    return Policy(
        policy_id=str(payload["policy_id"]), effect=str(payload["effect"]),
        permissions=permissions,
        principal_ids=frozenset(payload.get("principal_ids", [])),
        role_names=frozenset(payload.get("role_names", [])),
        owner_only=bool(payload.get("owner_only", False)),
        declared_by=str(payload.get("declared_by", "")),
        approved_by=str(payload.get("approved_by", "")),
        declared_at=str(payload.get("declared_at", "")),
    )


class AuthorizationPlatform:
    def __init__(self, config=None):
        self.config = config or AuthorizationConfig()
        self.store = JsonlStore(self.config.store_path)
        self.policies = []
        for record in self.store.records:
            if record.get("kind") == "policy":
                self.policies.append(_parse_policy(record["policy"]))

    def declare_policy(self, payload: dict) -> Policy:
        policy = _parse_policy(payload)
        if not policy.declared_by:
            raise ValueError("declared_by is required")
        self.policies.append(policy)
        self.store.append({"kind": "policy", "policy": {
            "policy_id": policy.policy_id, "effect": policy.effect,
            "permissions": sorted(p.name for p in policy.permissions),
            "principal_ids": sorted(policy.principal_ids),
            "role_names": sorted(policy.role_names),
            "owner_only": policy.owner_only,
            "declared_by": policy.declared_by,
            "approved_by": policy.approved_by,
            "declared_at": policy.declared_at}})
        return policy

    def summary(self, now=None) -> dict:
        now = now or datetime.now(timezone.utc)
        if not self.policies:
            return {"status": "insufficient data", "ready": False,
                    "policies": 0, "blockers": ["no policies declared"],
                    "disclaimer": DISCLAIMER}
        blockers = []
        covered = {p.resource_family for policy in self.policies
                   if policy.effect == "allow" for p in policy.permissions}
        for family in RESOURCE_FAMILIES:
            if family not in covered:
                blockers.append(f"no allow policy covers {family} APIs")
        for policy in self.policies:
            if self.config.require_second_person_approval and (
                    not policy.approved_by
                    or policy.approved_by == policy.declared_by):
                blockers.append(
                    f"policy {policy.policy_id} lacks independent approval")
            if policy.declared_at:
                try:
                    declared = datetime.fromisoformat(
                        policy.declared_at.replace("Z", "+00:00"))
                    if declared.tzinfo is None:
                        declared = declared.replace(tzinfo=timezone.utc)
                    age = (now - declared).days
                    if age > self.config.max_policy_age_days:
                        blockers.append(f"policy {policy.policy_id} is stale")
                except ValueError:
                    blockers.append(f"policy {policy.policy_id} bad declared_at")
            else:
                blockers.append(f"policy {policy.policy_id} lacks declared_at")
        ready = not blockers
        return {"status": "ready" if ready else "blocked", "ready": ready,
                "policies": len(self.policies),
                "covered_families": sorted(covered),
                "blockers": blockers, "disclaimer": DISCLAIMER}
