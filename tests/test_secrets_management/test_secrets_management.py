import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.secrets_management.config import SecretsConfig
from src.secrets_management.platform import SecretsPlatform
from src.secrets_management.reports import build_report
from src.secrets_management.store import AuditStore

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)

def payload(**over):
    base = {
        "name": "LLM_API_KEY", "environment": "production",
        "reference": "secret-store://llm/production/api-key",
        "source_kind": "secret_store", "owner": "platform",
        "purpose": "API authentication", "criticality": "critical",
        "consumers": ["api"],
        "issued_at": (NOW - timedelta(days=10)).isoformat(),
        "last_rotated_at": (NOW - timedelta(days=10)).isoformat(),
        "rotation_interval_days": 60,
        "declared_at": NOW.isoformat(),
    }
    base.update(over)
    return base

class SecretsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = SecretsConfig(store_path=str(Path(self.tmp.name) / "a.jsonl"))
        self.p = SecretsPlatform(cfg, AuditStore(cfg.store_path))

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_inventory_is_insufficient_data(self):
        self.assertEqual(self.p.dashboard(NOW)["verdict"],
                         "insufficient data")

    def test_healthy_reference(self):
        self.p.declare_reference(payload())
        self.assertEqual(self.p.dashboard(NOW)["verdict"], "healthy")

    def test_value_field_rejected(self):
        with self.assertRaises(ValueError):
            self.p.declare_reference(payload(secret_value="x"))

    def test_nested_value_field_rejected(self):
        with self.assertRaises(ValueError):
            self.p.declare_reference(payload(meta={"password": "x"}))

    def test_value_looking_reference_rejected(self):
        with self.assertRaises(ValueError):
            self.p.declare_reference(payload(reference="sk-abc123"))

    def test_assignment_reference_rejected(self):
        with self.assertRaises(ValueError):
            self.p.declare_reference(payload(reference="LLM_API_KEY=abc"))

    def test_owner_and_purpose_required(self):
        with self.assertRaises(ValueError):
            self.p.declare_reference(payload(owner=""))

    def test_overdue_rotation(self):
        self.p.declare_reference(payload(
            last_rotated_at=(NOW - timedelta(days=70)).isoformat()))
        self.assertEqual(self.p.dashboard(NOW)["verdict"],
                         "action_required")

    def test_due_soon(self):
        self.p.declare_reference(payload(
            last_rotated_at=(NOW - timedelta(days=40)).isoformat()))
        ev = self.p.evaluate(list(self.p.references.values())[0], NOW)
        self.assertEqual(ev["status"], "due_soon")

    def test_expired(self):
        self.p.declare_reference(payload(
            expires_at=(NOW - timedelta(days=1)).isoformat()))
        ev = self.p.evaluate(list(self.p.references.values())[0], NOW)
        self.assertEqual(ev["status"], "expired")

    def test_no_schedule_is_insufficient_data(self):
        self.p.declare_reference(payload(
            issued_at=None, last_rotated_at=None,
            rotation_interval_days=None))
        self.assertEqual(self.p.dashboard(NOW)["verdict"],
                         "insufficient data")

    def test_compromised_rotates_now(self):
        self.p.declare_reference(payload(compromised=True))
        plan = self.p.rotation_plan(
            {"environment": "production", "name": "LLM_API_KEY"}, NOW)
        self.assertEqual(plan["status"], "rotate_now")
        self.assertIn("incident", plan["steps"][0])
        self.assertFalse(plan["executes"])
        self.assertTrue(plan["requires_human_approval"])

    def test_isolation_violation_same_reference(self):
        self.p.declare_reference(payload())
        self.p.declare_reference(payload(environment="development"))
        self.assertEqual(len(self.p.isolation_violations()), 1)
        self.assertEqual(self.p.dashboard(NOW)["verdict"],
                         "action_required")

    def test_strict_env_file_flagged(self):
        self.p.declare_reference(payload(source_kind="env_file"))
        ev = self.p.evaluate(list(self.p.references.values())[0], NOW)
        self.assertIn("strict_environment_uses_env_file", ev["issues"])

    def test_critical_interval_ceiling(self):
        self.p.declare_reference(payload(rotation_interval_days=365))
        ev = self.p.evaluate(list(self.p.references.values())[0], NOW)
        self.assertIn("critical_rotation_interval_too_long", ev["issues"])

    def test_missing_expected_blocks(self):
        self.p.declare_expected({"environment": "production",
                                 "names": ["LLM_API_KEY", "GROQ_API_KEY"]})
        self.p.declare_reference(payload())
        self.assertEqual(self.p.missing_expected(),
                         {"production": ["GROQ_API_KEY"]})

    def test_rotation_plan_unknown_reference(self):
        plan = self.p.rotation_plan(
            {"environment": "production", "name": "NOPE"}, NOW)
        self.assertEqual(plan["verdict"], "insufficient data")

    def test_store_replay_and_no_values_written(self):
        self.p.declare_reference(payload())
        cfg = self.p.config
        again = SecretsPlatform(cfg, AuditStore(cfg.store_path))
        self.assertEqual(len(again.references), 1)
        raw = Path(cfg.store_path).read_text()
        self.assertNotIn("secret_value", raw)

    def test_reports(self):
        self.p.declare_reference(payload())
        for kind in ("summary", "inventory", "rotation", "expiry"):
            self.assertEqual(build_report(kind, self.p, NOW)["cost"], 0.0)

if __name__ == "__main__":
    unittest.main()
