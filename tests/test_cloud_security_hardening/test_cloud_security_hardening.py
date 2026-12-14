import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.cloud_security_hardening.config import CONTROL_CATEGORIES, CloudSecurityConfig
from src.cloud_security_hardening.platform import CloudSecurityPlatform
from src.cloud_security_hardening.reports import build_report
from src.cloud_security_hardening.store import CloudSecurityStore

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)

def platform(store=None):
    return CloudSecurityPlatform(CloudSecurityConfig(store_path=""),
                                 store=store or CloudSecurityStore(None),
                                 clock=lambda: NOW)

def svc(name, kind, zone, exposure="private", **kw):
    base = {"name": name, "kind": kind, "zone": zone, "exposure": exposure,
            "owner": "vagner", "environment": "production",
            "encryption_in_transit": True}
    base.update(kw)
    return base

def fill(p):
    p.declare_service(svc("api", "api", "edge", "public",
                          tls_enabled=True, auth_required=True))
    p.declare_service(svc("worker", "internal", "application"))
    p.declare_service(svc("db", "database", "data", encryption_at_rest=True))
    for principal, actions in (("cicd", ["deploy:staging"]),
                               ("runtime", ["db:read", "secrets:read"]),
                               ("admin", ["infra:read"])):
        payload = {"name": principal, "principal_type": principal,
                   "actions": actions, "resources": ["llm/production"],
                   "environment": "production", "owner": "vagner"}
        if principal == "admin":
            payload.update(mfa_required=True, approved_by="reviewer",
                           max_session_hours=2)
        p.declare_policy(payload)
    for category in CONTROL_CATEGORIES:
        p.declare_control({"category": category, "status": "implemented",
                           "owner": "vagner", "evidence_ref": f"docs/{category}",
                           "reviewed_at": "2026-12-01T00:00:00Z"})
    p.declare_key_management({"strategy": "local-kms-declared", "owner": "vagner",
                              "key_rotation_days": 90,
                              "secret_rotation_days": 30,
                              "credential_rotation_days": 30})
    return p

class CloudSecurityTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        result = platform().evaluate()
        self.assertEqual(result["status"], "insufficient data")
        self.assertFalse(result["ready"])

    def test_full_baseline_ready(self):
        result = fill(platform()).evaluate()
        self.assertTrue(result["ready"], result["blockers"])
        self.assertEqual(result["control_coverage"]["ratio"], 1.0)

    def test_public_database_blocked(self):
        p = fill(platform())
        p.declare_service(svc("db", "database", "data", "public",
                              tls_enabled=True, auth_required=True,
                              encryption_at_rest=True))
        self.assertTrue(any("must remain private" in b
                            for b in p.evaluate()["blockers"]))

    def test_public_without_tls_auth_blocked(self):
        p = fill(platform())
        p.declare_service(svc("api", "api", "edge", "public"))
        blockers = p.evaluate()["blockers"]
        self.assertTrue(any("requires TLS" in b for b in blockers))
        self.assertTrue(any("requires authentication" in b for b in blockers))

    def test_wildcard_policy_blocked(self):
        p = fill(platform())
        p.declare_policy({"name": "bad", "principal_type": "service",
                          "actions": ["*"], "resources": ["*"],
                          "environment": "production", "owner": "vagner"})
        self.assertTrue(any("wildcard" in b for b in p.evaluate()["blockers"]))

    def test_admin_without_mfa_blocked(self):
        p = fill(platform())
        p.declare_policy({"name": "admin", "principal_type": "admin",
                          "actions": ["infra:read"], "resources": ["llm/production"],
                          "environment": "production", "owner": "vagner"})
        self.assertTrue(any("MFA" in b for b in p.evaluate()["blockers"]))

    def test_runtime_broad_privilege_blocked(self):
        p = fill(platform())
        p.declare_policy({"name": "runtime", "principal_type": "runtime",
                          "actions": ["iam:write"], "resources": ["llm/production"],
                          "environment": "production", "owner": "vagner"})
        self.assertTrue(any("runtime privileges" in b
                            for b in p.evaluate()["blockers"]))

    def test_stale_control_blocked(self):
        p = fill(platform())
        p.declare_control({"category": "secret_scan", "status": "implemented",
                           "owner": "vagner", "evidence_ref": "docs/scan",
                           "reviewed_at": "2026-01-01T00:00:00Z"})
        self.assertTrue(any("stale" in b for b in p.evaluate()["blockers"]))

    def test_not_applicable_requires_justification(self):
        with self.assertRaises(ValueError):
            platform().declare_control(
                {"category": "secret_scan", "status": "not_applicable",
                 "owner": "vagner", "reviewed_at": "2026-12-01T00:00:00Z"})

    def test_control_requires_evidence(self):
        with self.assertRaises(ValueError):
            platform().declare_control(
                {"category": "secret_scan", "status": "implemented",
                 "owner": "vagner", "reviewed_at": "2026-12-01T00:00:00Z"})

    def test_secret_field_rejected(self):
        with self.assertRaises(ValueError):
            platform().declare_service(svc("api", "api", "edge",
                                           api_key="should-not-be-here"))

    def test_rotation_over_limit_blocked(self):
        p = fill(platform())
        p.declare_key_management({"strategy": "x", "owner": "vagner",
                                  "key_rotation_days": 365,
                                  "secret_rotation_days": 30,
                                  "credential_rotation_days": 30})
        self.assertTrue(any("rotation limit" in b
                            for b in p.evaluate()["blockers"]))

    def test_encryption_not_declared_blocked(self):
        p = fill(platform())
        p.declare_service(svc("db", "database", "data"))
        self.assertTrue(any("encryption at rest" in b
                            for b in p.evaluate()["blockers"]))

    def test_store_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "baseline.jsonl")
            fill(platform(CloudSecurityStore(path)))
            replayed = platform(CloudSecurityStore(path))
            self.assertTrue(replayed.evaluate()["ready"])

    def test_reports_and_disclaimer(self):
        p = fill(platform())
        self.assertEqual(build_report("gaps", p)["gaps"], [])
        self.assertIn("does not prove", p.disclaimer)
        with self.assertRaises(ValueError):
            build_report("nope", p)

    def test_unknown_zone_rejected(self):
        with self.assertRaises(ValueError):
            platform().declare_service(svc("x", "api", "moon"))

if __name__ == "__main__":
    unittest.main()
