"""AuthorizationService: deterministic, deny-by-default evaluation.

Separate from authentication (#92) and from business logic. Policies are
injected, so they stay substitutable; every decision is recorded as an
authorization event (failures included) for observability/audit.
"""
from __future__ import annotations

import contextvars

from .models import (AccessDecision, AuthorizationContext, AuthorizationEvent,
                     Permission, Resource)

_current: contextvars.ContextVar = contextvars.ContextVar(
    "authorization_context", default=None)


def set_current_context(ctx):
    return _current.set(ctx)


def get_current_context():
    return _current.get()


def reset_current_context(token):
    _current.reset(token)


class AccessDenied(Exception):
    status_code = 403

    def __init__(self, decision: AccessDecision):
        super().__init__("access denied")  # generic: no policy internals leak
        self.decision = decision


class AuthorizationService:
    def __init__(self, policies=(), roles=(), event_sink=None):
        self._policies = tuple(policies)
        self._roles = {role.name: role for role in roles}
        self.events = []
        self._sink = event_sink

    def _record(self, decision):
        event = AuthorizationEvent(decision.principal_id, decision.resource,
                                   decision.action, decision.allowed,
                                   decision.reason)
        self.events.append(event)
        if self._sink is not None:
            self._sink(event)
        return decision

    def evaluate(self, ctx: AuthorizationContext, resource: Resource,
                 action: str) -> AccessDecision:
        permission = Permission(resource.family, action)
        label = f"{resource.family}/{resource.resource_id}"
        if ctx is None or not ctx.is_valid():
            return self._record(AccessDecision(
                False, getattr(ctx, "principal_id", ""), label, action,
                "unauthenticated_or_expired_context"))
        role_permissions = set()
        for name in ctx.roles:
            role = self._roles.get(name)
            if role is not None:
                role_permissions |= set(role.permissions)
        matched_allow = None
        for policy in self._policies:
            applies = (ctx.principal_id in policy.principal_ids
                       or bool(ctx.roles & policy.role_names))
            if not applies or permission not in policy.permissions:
                continue
            if policy.owner_only and resource.owner_id != ctx.principal_id:
                continue
            if policy.effect == "deny":  # explicit deny always wins
                return self._record(AccessDecision(
                    False, ctx.principal_id, label, action,
                    "explicit_deny", policy.policy_id))
            matched_allow = policy
        if matched_allow is not None:
            return self._record(AccessDecision(
                True, ctx.principal_id, label, action,
                "explicit_allow", matched_allow.policy_id))
        if permission in role_permissions and not any(
                p.effect == "deny" and permission in p.permissions
                and (ctx.principal_id in p.principal_ids
                     or bool(ctx.roles & p.role_names))
                for p in self._policies):
            return self._record(AccessDecision(
                True, ctx.principal_id, label, action, "role_permission"))
        # Deny by default: no implicit privilege, ever.
        return self._record(AccessDecision(
            False, ctx.principal_id, label, action, "deny_by_default"))

    def require(self, ctx, resource, action) -> AccessDecision:
        decision = self.evaluate(ctx, resource, action)
        if not decision.allowed:
            raise AccessDenied(decision)
        return decision

    # Endpoint/execution helpers: thin, explicit wrappers per API family.
    def authorize_endpoint(self, ctx, family, action, resource_id="collection",
                           owner_id=""):
        return self.require(ctx, Resource(resource_id, family, owner_id), action)

    def failures(self):
        return [e for e in self.events if not e.allowed]
