"""Unit/security tests for issue #93 (stdlib unittest, isolated)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.authorization.config import RESOURCE_FAMILIES
from src.authorization.models import (AuthorizationContext, Permission, Policy,
                                      Resource, Role, permission_catalog)
from src.authorization.platform import AuthorizationPlatform
from src.authorization.service import (AccessDenied, AuthorizationService,
                                       get_current_context,
                                       reset_current_context,
                                       set_current_context)

CTX = AuthorizationContext("alice", authenticated=True, roles=frozenset({"reader"}))


def allow_policy(**kw):
    base = dict(policy_id="p1", effect="allow",
                permissions=frozenset({Permission("memory", "read")}),
                principal_ids=frozenset({"alice"}),
                declared_by="bob", approved_by="carol",
                declared_at=datetime.now(timezone.utc).isoformat())
    base.update(kw)
    return Policy(**base)


class TestService(unittest.TestCase):
    def test_deny_by_default(self):
        svc = AuthorizationService()
        d = svc.evaluate(CTX, Resource("m1", "memory"), "read")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "deny_by_default")

    def test_explicit_allow(self):
        svc = AuthorizationService(policies=[allow_policy()])
        d = svc.evaluate(CTX, Resource("m1", "memory"), "read")
        self.assertTrue(d.allowed)
        self.assertEqual(d.policy_id, "p1")

    def test_explicit_deny_wins(self):
        deny = allow_policy(policy_id="p2", effect="deny")
        svc = AuthorizationService(policies=[allow_policy(), deny])
        self.assertFalse(svc.evaluate(CTX, Resource("m1", "memory"), "read").allowed)

    def test_unauthenticated_and_expired_denied(self):
        svc = AuthorizationService(policies=[allow_policy()])
        anon = AuthorizationContext("alice", authenticated=False)
        expired = AuthorizationContext(
            "alice", authenticated=True, expires_at="2020-01-01T00:00:00Z")
        self.assertFalse(svc.evaluate(anon, Resource("m1", "memory"), "read").allowed)
        self.assertFalse(svc.evaluate(expired, Resource("m1", "memory"), "read").allowed)

    def test_role_permission_and_least_privilege(self):
        role = Role("reader", frozenset({Permission("trace", "read")}))
        svc = AuthorizationService(roles=[role])
        self.assertTrue(svc.evaluate(CTX, Resource("t1", "trace"), "read").allowed)
        self.assertFalse(svc.evaluate(CTX, Resource("t1", "trace"), "execute").allowed)
        with self.assertRaises(ValueError):
            Role("superuser", frozenset(permission_catalog()))

    def test_owner_only_resource_access(self):
        svc = AuthorizationService(policies=[allow_policy(owner_only=True)])
        self.assertTrue(svc.evaluate(
            CTX, Resource("m1", "memory", owner_id="alice"), "read").allowed)
        self.assertFalse(svc.evaluate(
            CTX, Resource("m2", "memory", owner_id="mallory"), "read").allowed)

    def test_require_raises_generic_403_and_events_recorded(self):
        svc = AuthorizationService()
        with self.assertRaises(AccessDenied) as caught:
            svc.require(CTX, Resource("e1", "execution"), "execute")
        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(len(svc.failures()), 1)

    def test_context_propagation(self):
        token = set_current_context(CTX)
        try:
            self.assertIs(get_current_context(), CTX)
        finally:
            reset_current_context(token)
        self.assertIsNone(get_current_context())

    def test_invalid_permission_rejected(self):
        with self.assertRaises(ValueError):
            Permission("memory", "destroy")
        with self.assertRaises(ValueError):
            Policy("x", "allow", frozenset({Permission("memory", "read")}))


class TestPlatform(unittest.TestCase):
    def _payload(self, family):
        return {"policy_id": f"allow-{family}", "effect": "allow",
                "permissions": [f"{family}:read"],
                "principal_ids": ["alice"], "declared_by": "bob",
                "approved_by": "carol",
                "declared_at": datetime.now(timezone.utc).isoformat()}

    def test_empty_is_insufficient_data(self):
        summary = AuthorizationPlatform().summary()
        self.assertEqual(summary["status"], "insufficient data")
        self.assertFalse(summary["ready"])

    def test_full_family_coverage_ready(self):
        platform = AuthorizationPlatform()
        for family in RESOURCE_FAMILIES:
            platform.declare_policy(self._payload(family))
        self.assertTrue(platform.summary()["ready"])

    def test_self_approval_blocks(self):
        platform = AuthorizationPlatform()
        payload = self._payload("memory")
        payload["approved_by"] = "bob"
        platform.declare_policy(payload)
        self.assertFalse(platform.summary()["ready"])

    def test_secret_field_rejected(self):
        platform = AuthorizationPlatform()
        payload = self._payload("memory")
        payload["api_key"] = "should-never-be-stored"
        with self.assertRaises(ValueError):
            platform.declare_policy(payload)


if __name__ == "__main__":
    unittest.main()
