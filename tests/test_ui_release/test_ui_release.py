"""Isolated tests for the UI Release Readiness gate + scanner (#118)."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.ui_release.catalog import ALL_TOPICS  # noqa: E402
from src.ui_release.config import UiReleaseConfig  # noqa: E402
from src.ui_release.platform import UiReleasePlatform  # noqa: E402
from src.ui_release.scanner import scan_frontend  # noqa: E402
from src.ui_release.store import JsonlStore  # noqa: E402


def _platform():
    return UiReleasePlatform(UiReleaseConfig(store_path=""),
                             store=JsonlStore(""))


def _full_payload(findings=None):
    return {
        "declared_by": "dev-a",
        "approved_by": "dev-b",
        "declared_at": datetime.now(timezone.utc).isoformat(),
        "related_issues": {"issue_117": True},
        "compatibility": {"v1_29": True, "v1_30": True},
        "topics": {topic: f"docs/ui/release-readiness.md#{topic}"
                   for topic in ALL_TOPICS},
        "findings": findings or [],
    }


class GateTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        gate = _platform().gate()
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")

    def test_full_declaration_ready(self):
        gate = _platform().declare(_full_payload(findings=[
            {"id": "F-1", "severity": "critical", "status": "resolved"},
            {"id": "F-2", "severity": "medium", "status": "classified",
             "classification": "accepted debt, tracked"},
        ]))
        self.assertTrue(gate["ready"], gate["blockers"])
        self.assertEqual(gate["covered"], len(ALL_TOPICS))

    def test_open_critical_blocks(self):
        gate = _platform().declare(_full_payload(findings=[
            {"id": "F-9", "severity": "critical", "status": "open",
             "classification": "known"}]))
        self.assertFalse(gate["ready"])
        self.assertTrue(any("critical" in b for b in gate["blockers"]))

    def test_unclassified_remaining_blocks(self):
        gate = _platform().declare(_full_payload(findings=[
            {"id": "F-3", "severity": "low", "status": "open"}]))
        self.assertFalse(gate["ready"])
        self.assertTrue(any("unclassified" in b for b in gate["blockers"]))

    def test_same_approver_blocks_and_secret_field_rejected(self):
        payload = _full_payload()
        payload["approved_by"] = payload["declared_by"]
        self.assertFalse(_platform().declare(payload)["ready"])
        bad = _full_payload()
        bad["api_key"] = "should-never-be-accepted"
        with self.assertRaises(ValueError):
            _platform().declare(bad)


class ScannerTests(unittest.TestCase):
    def test_scan_detects_without_leaking_values(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "view.js"), "w") as fh:
                fh.write("el.innerHTML = x;\nlocalStorage.setItem('a','b');\n"
                         "fetch('/ask');\n")
            with open(os.path.join(root, "config.json"), "w") as fh:
                fh.write('{"apiKey": "fake-value-for-test"}\n')
            with open(os.path.join(root, "api-client.js"), "w") as fh:
                fh.write("fetch('/health');\n")
            result = scan_frontend(root)
            rules = {f["rule"] for f in result["findings"]}
            self.assertEqual(result["status"], "findings")
            self.assertTrue({"inner_html", "web_storage",
                             "fetch_outside_api_client",
                             "secret_like_config_value"} <= rules)
            self.assertNotIn("fake-value-for-test", repr(result))

    def test_scan_clean_and_missing_dir(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "view.js"), "w") as fh:
                fh.write("el.textContent = value;\n")
            self.assertEqual(scan_frontend(root)["status"], "clean")
        self.assertEqual(scan_frontend("/nonexistent-xyz")["status"],
                         "insufficient data")


if __name__ == "__main__":
    unittest.main()
