import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.security_architecture.models import CATEGORIES
from src.security_architecture.platform import SecurityArchitecturePlatform
from src.security_architecture.reports import build_report

def declare_all(p, approve=True, approved_at="2026-12-01T00:00:00+00:00"):
    for category, names in CATEGORIES.items():
        for name in names:
            payload = {"category": category, "name": name, "owner": "security",
                       "description": f"{category} {name}", "declared_by": "alice"}
            if category == "boundary":
                payload.update(enforcement_point="api middleware",
                               default_decision="deny", failure_mode="fail_secure")
            if category == "policy":
                payload["exception_process"] = "none"
            p.declare(payload)
            if approve:
                p.approve({"category": category, "name": name,
                           "approved_by": "bob", "approved_at": approved_at})

class TestSecurityArchitecture(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        ev = SecurityArchitecturePlatform().evaluate()
        self.assertEqual(ev["status"], "insufficient data"); self.assertFalse(ev["ready"])
    def test_complete_reviewed_is_ready(self):
        p = SecurityArchitecturePlatform(); declare_all(p)
        ev = p.evaluate(now="2026-12-06T00:00:00+00:00")
        self.assertTrue(ev["ready"]); self.assertEqual(ev["coverage_ratio"], 1.0)
    def test_unapproved_blocks(self):
        p = SecurityArchitecturePlatform(); declare_all(p, approve=False)
        self.assertFalse(p.evaluate()["ready"])
    def test_stale_review_blocks(self):
        p = SecurityArchitecturePlatform()
        declare_all(p, approved_at="2025-01-01T00:00:00+00:00")
        ev = p.evaluate(now="2026-12-06T00:00:00+00:00")
        self.assertFalse(ev["ready"]); self.assertTrue(any("stale" in b for b in ev["blockers"]))
    def test_boundary_must_default_deny(self):
        p = SecurityArchitecturePlatform()
        with self.assertRaises(ValueError):
            p.declare({"category":"boundary","name":"authentication","owner":"s",
                       "description":"d","declared_by":"a","enforcement_point":"api",
                       "default_decision":"allow","failure_mode":"fail_secure"})
    def test_boundary_must_fail_secure(self):
        p = SecurityArchitecturePlatform()
        with self.assertRaises(ValueError):
            p.declare({"category":"boundary","name":"audit","owner":"s",
                       "description":"d","declared_by":"a","enforcement_point":"api",
                       "default_decision":"deny","failure_mode":"fail_open"})
    def test_unknown_item_rejected(self):
        with self.assertRaises(ValueError):
            SecurityArchitecturePlatform().declare(
                {"category":"policy","name":"nope","owner":"s","description":"d",
                 "declared_by":"a","exception_process":"none"})
    def test_owner_required(self):
        with self.assertRaises(ValueError):
            SecurityArchitecturePlatform().declare(
                {"category":"principle","name":"least_privilege","description":"d",
                 "declared_by":"a"})
    def test_self_approval_rejected(self):
        p = SecurityArchitecturePlatform()
        p.declare({"category":"principle","name":"least_privilege","owner":"s",
                   "description":"d","declared_by":"alice"})
        with self.assertRaises(ValueError):
            p.approve({"category":"principle","name":"least_privilege","approved_by":"alice"})
    def test_secret_field_rejected(self):
        with self.assertRaises(ValueError):
            SecurityArchitecturePlatform().declare(
                {"category":"policy","name":"secrets","owner":"s","description":"d",
                 "declared_by":"a","exception_process":"none","api_key":"x"})
    def test_security_context_wildcard_rejected(self):
        with self.assertRaises(ValueError):
            SecurityArchitecturePlatform().declare_security_context(
                {"subject_ref":"user:1","roles":["reader"],"scopes":["*"],
                 "authentication_method":"api_key","issued_at":"2026-12-01T00:00:00+00:00",
                 "expires_at":"2026-12-02T00:00:00+00:00"})
    def test_security_context_ok(self):
        p = SecurityArchitecturePlatform()
        out = p.declare_security_context(
            {"subject_ref":"user:1","roles":["reader"],"scopes":["read"],
             "authentication_method":"api_key","issued_at":"2026-12-01T00:00:00+00:00",
             "expires_at":"2026-12-02T00:00:00+00:00"})
        self.assertEqual(out["security_context"], "declared")
    def test_reports_and_disclaimer(self):
        p = SecurityArchitecturePlatform()
        self.assertIn("not that the system is secure", build_report("summary", p)["disclaimer"])
        self.assertIn("boundary", build_report("catalog", p)["catalog"])
        with self.assertRaises(ValueError): build_report("nope", p)

if __name__ == "__main__":
    unittest.main()
