"""Tests for the UI architecture blueprint gate (issue #101)."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.ui_architecture.catalog import (  # noqa: E402
    ALL_TOPICS, COGNITIVE_STAGES, PAGES, stage_progress,
    valid_execution_transition)
from src.ui_architecture.config import UiArchitectureConfig  # noqa: E402
from src.ui_architecture.platform import UiArchitecturePlatform  # noqa: E402
from src.ui_architecture.store import JsonlStore  # noqa: E402
from src.ui_architecture.tokens import (  # noqa: E402
    COLORS, contrast_report, contrast_ratio)

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)


def platform(tmp):
    return UiArchitecturePlatform(
        UiArchitectureConfig(store_path=str(Path(tmp) / "ui.jsonl")),
        JsonlStore(str(Path(tmp) / "ui.jsonl")))


def full_declaration(**overrides):
    payload = {
        "declared_by": "dev", "approved_by": "reviewer",
        "declared_at": "2026-12-06T00:00:00+00:00",
        "validated_v1_29_contract": True,
        "validated_v1_30_security": True,
        "validated_accessibility": True,
        "validated_responsive": True,
        "topics": {topic: "docs/ui/architecture.md"
                   for topic in ALL_TOPICS},
    }
    payload.update(overrides)
    return payload


class GateTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = platform(tmp).gate(NOW)
            self.assertEqual(gate["status"], "insufficient data")
            self.assertFalse(gate["ready"])
            self.assertTrue(gate["contrast_all_pass_aa"])

    def test_full_declaration_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = platform(tmp).declare(full_declaration())
            # declare() uses wall clock; re-check with injected now.
            self.assertIn(gate["status"], ("ready", "blocked"))
            with tempfile.TemporaryDirectory() as tmp2:
                p = platform(tmp2)
                p.declare(full_declaration())
                self.assertTrue(p.gate(NOW)["ready"])

    def test_missing_topic_and_validation_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            payload = full_declaration(validated_accessibility=False)
            del payload["topics"]["accessibility_baseline"]
            p.declare(payload)
            gate = p.gate(NOW)
            self.assertFalse(gate["ready"])
            self.assertTrue(any("missing topics" in b
                                for b in gate["blockers"]))
            self.assertTrue(any("validated_accessibility" in b
                                for b in gate["blockers"]))

    def test_same_approver_and_stale_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            p.declare(full_declaration(approved_by="dev"))
            self.assertFalse(p.gate(NOW)["ready"])
            p.declare(full_declaration(
                declared_at="2025-01-01T00:00:00+00:00"))
            self.assertFalse(p.gate(NOW)["ready"])

    def test_unknown_topic_and_secret_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = platform(tmp)
            with self.assertRaises(ValueError):
                p.declare(full_declaration(topics={"nope": "docs/x.md"}))
            with self.assertRaises(ValueError):
                p.declare(full_declaration(api_key="fake-value"))


class CatalogTests(unittest.TestCase):
    def test_pages_and_transitions(self):
        self.assertEqual(set(PAGES), {"query", "execution", "history",
                                      "system_status"})
        self.assertTrue(valid_execution_transition("running", "succeeded"))
        self.assertFalse(valid_execution_transition("succeeded", "running"))
        self.assertFalse(valid_execution_transition("created", "succeeded"))

    def test_stage_progress_declared_only(self):
        progress = stage_progress({"understanding": "completed",
                                   "retrieval": "active"})
        self.assertEqual(progress["completed"], 1)
        self.assertEqual(progress["stages"]["reasoning"], "pending")
        self.assertEqual(set(progress["stages"]), set(COGNITIVE_STAGES))
        with self.assertRaises(ValueError):
            stage_progress({"invented": "completed"})
        with self.assertRaises(ValueError):
            stage_progress({"reasoning": "halfway"})


class TokenTests(unittest.TestCase):
    def test_contrast_aa_all_pairs(self):
        report = contrast_report()
        self.assertTrue(report["all_pass"], report)
        self.assertGreater(contrast_ratio("#000000", "#FFFFFF"), 20)

    def test_css_and_json_mirrors_match_tokens(self):
        css = (ROOT / "frontend/design-system/tokens.css").read_text(
            encoding="utf-8")
        for name, value in COLORS.items():
            var = "--color-" + name.replace("_", "-")
            self.assertIn(f"{var}: {value};", css)
        data = json.loads((ROOT / "frontend/design-system/tokens.json")
                          .read_text(encoding="utf-8"))
        self.assertEqual(data["colors"], COLORS)


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "frontend/preview/index.html").read_text(
            encoding="utf-8")

    def test_accessible_shell(self):
        for marker in ('lang="pt-BR"', 'class="skip-link"',
                       'aria-label="Principal"', "<main",
                       'aria-current="page"', 'aria-live="polite"',
                       'for="pergunta"', 'aria-describedby="pergunta-dica"',
                       "<caption>", 'scope="col"'):
            self.assertIn(marker, self.html)

    def test_no_credential_or_external_calls(self):
        lowered = self.html.lower()
        for forbidden in ("api-key", "apikey", "password", "localstorage",
                          "http://", "https://", "fetch("):
            self.assertNotIn(forbidden, lowered)
        self.assertIsNone(re.search(r"<script", lowered))


if __name__ == "__main__":
    unittest.main()
