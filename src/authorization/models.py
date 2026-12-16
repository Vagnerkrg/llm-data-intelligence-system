"""Authorization models: Permission, Role, Policy, Resource, Action,
AuthorizationContext and AccessDecision (issue #93)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import ACTIONS, RESOURCE_FAMILIES

SECRET_HINTS = ("secret", "password", "token", "api_key", "credential", "private_key")


def reject_secret_fields(payload, path=""):
    if isinstance(payload, dict):
        for key, value in payload.items():
            lowered = str(key).lower()
            if any(hint in lowered for hint in SECRET_HINTS):
                raise ValueError(f"secret-like field rejected: {path}{key}")
            reject_secret_fields(value, f"{path}{key}.")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            reject_secret_fields(item, path)


@dataclass(frozen=True)
class Permission:
    resource_family: str
    action: str

    def __post_init__(self):
        if self.resource_family not in RESOURCE_FAMILIES:
            raise ValueError(f"unknown resource family: {self.resource_family}")
        if self.action not in ACTIONS:
            raise ValueError(f"unknown action: {self.action}")

    @property
    def name(self) -> str:
        return f"{self.resource_family}:{self.action}"


def permission_catalog():
    """Explicit read/execute/admin permissions per protected API family."""
    return [Permission(family, action)
            for family in RESOURCE_FAMILIES for action in ACTIONS]


@dataclass(frozen=True)
class Role:
    name: str
    permissions: frozenset = frozenset()  # of Permission

    def __post_init__(self):
        if not self.name.strip():
            raise ValueError("role name is required")
        # Least privilege: a role may not silently hold every permission.
        if len(self.permissions) >= len(permission_catalog()):
            raise ValueError("wildcard-equivalent role rejected (least privilege)")


@dataclass(frozen=True)
class Resource:
    resource_id: str
    family: str
    owner_id: str = ""

    def __post_init__(self):
        if self.family not in RESOURCE_FAMILIES:
            raise ValueError(f"unknown resource family: {self.family}")
        if not self.resource_id.strip():
            raise ValueError("resource_id is required")


@dataclass(frozen=True)
class Policy:
    policy_id: str
    effect: str  # "allow" | "deny"
    permissions: frozenset = frozenset()
    principal_ids: frozenset = frozenset()
    role_names: frozenset = frozenset()
    owner_only: bool = False
    declared_by: str = ""
    approved_by: str = ""
    declared_at: str = ""

    def __post_init__(self):
        if self.effect not in ("allow", "deny"):
            raise ValueError("policy effect must be allow or deny")
        if not self.permissions:
            raise ValueError("policy needs at least one explicit permission")
        if not self.principal_ids and not self.role_names:
            raise ValueError("policy needs principals or roles (no implicit grant)")


@dataclass(frozen=True)
class AuthorizationContext:
    principal_id: str
    authenticated: bool = False
    roles: frozenset = frozenset()
    expires_at: str = ""

    def is_valid(self, now=None) -> bool:
        if not self.authenticated or not self.principal_id.strip():
            return False
        if self.expires_at:
            now = now or datetime.now(timezone.utc)
            try:
                expiry = datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
            except ValueError:
                return False
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            return now < expiry
        return True


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    principal_id: str
    resource: str
    action: str
    reason: str
    policy_id: str = ""

    def as_dict(self):
        return {"allowed": self.allowed, "principal_id": self.principal_id,
                "resource": self.resource, "action": self.action,
                "reason": self.reason, "policy_id": self.policy_id}


@dataclass
class AuthorizationEvent:
    principal_id: str
    resource: str
    action: str
    allowed: bool
    reason: str
    at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
