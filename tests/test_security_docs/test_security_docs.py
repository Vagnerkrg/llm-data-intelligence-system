"""Tests for the security documentation gate (issue #100)."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from src.security_docs.catalog import ALL_TOPICS, MODULE_DOCS
from src.security_docs.config import SecurityDocsConfig
from src.security_docs.platform import SecurityDocsPlatform
from src.security_docs.store import JsonlStore

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)


def platform() -> SecurityDocsPlatform:
    return SecurityDocsPlatform(
        SecurityDocsConfig(store_path=""), store=JsonlStore(""))


def full_payload(**overrides) -> dict:
    payload = {
        "declared_by": "author",
        "approved_by": "reviewer",
        "declared_at": NOW.isoformat(),
        "validated_against_implementation": True,
        "validated_against_issue_99": True,
        "compatibility": {"v1_27": True, "v1_28": True, "v1_29": True},
        "topics": {topic: "docs/security-governance/architecture.md"
                   for topic in ALL_TOPICS},
    }
    payload.update(overrides)
    return payload


class SecurityDocsGateTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        gate = platform().gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")
        self.assertEqual(gate["cost"], 0.0)

    def test_full_declaration_ready(self):
        gate = platform().declare(full_payload())
        # declare() gates against wall clock; re-gate at NOW instead.
        self.assertIn("covered", gate)
        p = platform()
        p.declare(full_payload())
        gate = p.gate(now=NOW)
        self.assertTrue(gate["ready"], gate["blockers"])
        self.assertEqual(gate["covered"], len(ALL_TOPICS))

    def test_missing_topic_blocks(self):
        payload = full_payload()
        del payload["topics"]["threat_model"]
        p = platform()
        p.declare(payload)
        gate = p.gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertTrue(any("threat_model" in b for b in gate["blockers"]))

    def test_unknown_topic_rejected(self):
        payload = full_payload()
        payload["topics"]["nope"] = "docs/x.md"
        with self.assertRaises(ValueError):
            platform().declare(payload)

    def test_empty_doc_ref_rejected(self):
        payload = full_payload()
        payload["topics"]["authentication"] = "  "
        with self.assertRaises(ValueError):
            platform().declare(payload)

    def test_non_https_ref_rejected(self):
        payload = full_payload()
        payload["topics"]["authentication"] = "http://example.invalid/x"
        with self.assertRaises(ValueError):
            platform().declare(payload)

    def test_validation_flags_required(self):
        p = platform()
        p.declare(full_payload(validated_against_issue_99=False))
        gate = p.gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertTrue(any("#99" in b for b in gate["blockers"]))

    def test_compatibility_required(self):
        p = platform()
        p.declare(full_payload(
            compatibility={"v1_27": True, "v1_28": True}))
        gate = p.gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertTrue(any("v1_29" in b for b in gate["blockers"]))

    def test_independent_approval_required(self):
        p = platform()
        p.declare(full_payload(approved_by="author"))
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_stale_declaration_blocks(self):
        old = (NOW - timedelta(days=181)).isoformat()
        p = platform()
        p.declare(full_payload(declared_at=old))
        gate = p.gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertTrue(any("stale" in b for b in gate["blockers"]))

    def test_secret_like_field_rejected(self):
        payload = full_payload()
        payload["api_key"] = "fake-value-for-test"
        with self.assertRaises(ValueError):
            platform().declare(payload)

    def test_catalog_covers_issue_topics(self):
        for topic in ("authentication", "authorization",
                      "input_security", "secrets_management",
                      "data_protection", "audit_trail",
                      "tool_governance", "cognitive_governance",
                      "evolution_governance", "threat_model",
                      "future_ui_requirements", "deployment_preparation",
                      "security_testing", "security_runbook"):
            self.assertIn(topic, ALL_TOPICS)
        self.assertIn("consolidated", MODULE_DOCS)

    def test_summary_shape(self):
        summary = platform().summary()
        self.assertEqual(summary["cost"], 0.0)
        self.assertIn("module_docs", summary)
        self.assertIn("areas", summary)


if __name__ == "__main__":
    unittest.main()
