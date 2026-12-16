"""Tests for audit trail (#97): unit, security, persistence, regression."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.audit_trail.config import AuditTrailConfig
from src.audit_trail.core import sanitize_metadata
from src.audit_trail.platform import CAPABILITIES, AuditTrailService


class AuditTrailTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "audit.jsonl")
        self.service = AuditTrailService(
            AuditTrailConfig(store_path=self.path))

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, **overrides):
        kwargs = dict(event_type="authorization_denied", action="read",
                      resource_type="execution", resource_id="exec-1",
                      outcome="denied", principal_id="user-1",
                      execution_id="exec-1", correlation_id="corr-1")
        kwargs.update(overrides)
        return self.service.record(**kwargs)

    def test_record_and_query_by_execution_actor_resource_action(self):
        self.record()
        self.record(event_type="execution_completed", action="execute",
                    outcome="success", principal_id="user-2")
        self.assertEqual(len(self.service.query(execution_id="exec-1")), 2)
        self.assertEqual(len(self.service.query(actor="user-1")), 1)
        self.assertEqual(len(self.service.query(resource="execution")), 2)
        self.assertEqual(len(self.service.query(action="execute")), 1)
        self.assertEqual(len(self.service.query(
            event_type="authorization_denied")), 1)

    def test_query_by_period(self):
        event = self.record()
        stamp = event.timestamp
        self.assertEqual(len(self.service.query(since=stamp)), 1)
        self.assertEqual(len(self.service.query(
            until="2000-01-01T00:00:00+00:00")), 0)

    def test_secrets_never_stored(self):
        self.record(metadata={"api_key": "fake-value", "note": "ok",
                              "nested": {"password": "fake"},
                              "leak": "Bearer abcdefgh12345678"})
        raw = Path(self.path).read_text(encoding="utf-8")
        self.assertNotIn("fake-value", raw)
        self.assertNotIn("abcdefgh12345678", raw)
        stored = json.loads(raw.splitlines()[0])
        self.assertNotIn("api_key", stored["metadata"])
        self.assertEqual(stored["metadata"]["note"], "ok")
        self.assertEqual(stored["metadata"]["leak"], "[REDACTED]")

    def test_sanitize_metadata_drops_secret_fields(self):
        self.assertEqual(sanitize_metadata({"token": "x", "a": 1}),
                         {"a": 1})

    def test_hash_chain_valid_and_tamper_detected(self):
        self.record()
        self.record(action="execute", outcome="allowed",
                    event_type="authorization_allowed")
        self.assertTrue(self.service.verify_chain()["valid"])
        lines = Path(self.path).read_text(encoding="utf-8").splitlines()
        record = json.loads(lines[0])
        record["outcome"] = "allowed"  # tamper
        lines[0] = json.dumps(record)
        Path(self.path).write_text("\n".join(lines) + "\n",
                                   encoding="utf-8")
        chain = self.service.verify_chain()
        self.assertFalse(chain["valid"])
        self.assertEqual(chain["broken_at"], 0)

    def test_persistence_across_instances(self):
        self.record()
        other = AuditTrailService(AuditTrailConfig(store_path=self.path))
        self.assertEqual(other.summary()["events"], 1)
        self.assertTrue(other.verify_chain()["valid"])

    def test_audit_failure_is_safe_and_counted(self):
        result = self.service.record("not_a_type", "read", "execution",
                                     "denied")
        self.assertIsNone(result)
        self.assertEqual(self.service.summary()["record_failures"], 1)

    def test_gate_insufficient_data_when_empty(self):
        gate = self.service.gate()
        self.assertEqual(gate["status"], "insufficient data")
        self.assertFalse(gate["ready"])

    def declare_ready(self):
        self.service.declare({
            "declared_by": "alice", "approved_by": "bob",
            "declared_at": datetime.now(timezone.utc).isoformat(),
            "capabilities": list(CAPABILITIES),
            "retention_days": 365,
            "access_control": {"read_scope": "admin", "owner": "alice"},
        })

    def test_gate_ready_with_full_declaration(self):
        self.record()
        self.declare_ready()
        self.assertTrue(self.service.gate()["ready"])

    def test_gate_blocks_same_approver_and_bad_retention(self):
        self.service.declare({
            "declared_by": "alice", "approved_by": "alice",
            "declared_at": datetime.now(timezone.utc).isoformat(),
            "capabilities": list(CAPABILITIES),
            "retention_days": 0,
            "access_control": {"read_scope": "read", "owner": ""},
        })
        gate = self.service.gate()
        self.assertFalse(gate["ready"])
        self.assertGreaterEqual(len(gate["blockers"]), 3)

    def test_event_schema_fields(self):
        event = self.record(severity="high",
                            security_context={"scope": "execute",
                                              "token": "fake"})
        payload = event.to_dict()
        for key in ("event_id", "event_type", "timestamp", "actor",
                    "action", "resource", "execution_id",
                    "correlation_id", "outcome", "metadata",
                    "previous_hash", "event_hash"):
            self.assertIn(key, payload)
        self.assertEqual(payload["actor"]["principal_id"], "user-1")
        self.assertNotIn("token", payload["security_context"])


if __name__ == "__main__":
    unittest.main()
