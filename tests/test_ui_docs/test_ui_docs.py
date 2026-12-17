"""Tests for the UI documentation gate (issue #113)."""
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.ui_docs.catalog import ALL_TOPICS  # noqa: E402
from src.ui_docs.config import UiDocsConfig  # noqa: E402
from src.ui_docs.platform import UiDocsPlatform  # noqa: E402
from src.ui_docs.store import JsonlStore  # noqa: E402

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)


def platform():
    return UiDocsPlatform(UiDocsConfig(store_path=""),
                          store=JsonlStore(""))


def full_payload(**overrides):
    payload = {
        "declared_by": "dev-a", "approved_by": "dev-b",
        "declared_at": NOW.isoformat(),
        "validated_against_implementation": True,
        "validated_against_issue_112": True,
        "compatibility": {"v1_29": True, "v1_30": True},
        "topics": {topic: "docs/ui/overview.md" for topic in ALL_TOPICS},
    }
    payload.update(overrides)
    return payload


class UiDocsGateTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        gate = platform().gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")

    def test_full_declaration_ready(self):
        p = platform()
        p.declare(full_payload())
        gate = p.gate(now=NOW)
        self.assertTrue(gate["ready"], gate["blockers"])
        self.assertEqual(gate["covered"], len(ALL_TOPICS))

    def test_missing_topic_blocks(self):
        payload = full_payload()
        payload["topics"] = dict(payload["topics"])
        payload["topics"].pop(ALL_TOPICS[0])
        p = platform()
        p.declare(payload)
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_same_approver_blocks(self):
        p = platform()
        p.declare(full_payload(approved_by="dev-a"))
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_unvalidated_blocks(self):
        p = platform()
        p.declare(full_payload(validated_against_issue_112=False))
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_incompatible_blocks(self):
        p = platform()
        p.declare(full_payload(compatibility={"v1_29": True}))
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_unknown_topic_rejected(self):
        payload = full_payload()
        payload["topics"] = {"nope": "docs/ui/overview.md"}
        with self.assertRaises(ValueError):
            platform().declare(payload)

    def test_secret_field_rejected(self):
        with self.assertRaises(ValueError):
            platform().declare(full_payload(api_key="x"))

    def test_http_ref_rejected(self):
        payload = full_payload()
        payload["topics"] = {t: "http://example.com" for t in ALL_TOPICS}
        with self.assertRaises(ValueError):
            platform().declare(payload)

    def test_stale_blocks(self):
        p = platform()
        p.declare(full_payload(declared_at="2025-01-01T00:00:00+00:00"))
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_catalog_covers_issue_areas(self):
        self.assertGreaterEqual(len(ALL_TOPICS), 50)
        self.assertIn("cognitive_trace", ALL_TOPICS)
        self.assertIn("ui_runbook", ALL_TOPICS)

    def test_summary_has_module_docs(self):
        summary = platform().summary()
        self.assertIn("consolidated", summary["module_docs"])
        self.assertEqual(summary["cost"], 0.0)


if __name__ == "__main__":
    unittest.main()
