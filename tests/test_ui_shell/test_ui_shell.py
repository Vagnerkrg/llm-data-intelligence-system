"""Tests for the UI Application Shell (issue #102).

Component/navigation/layout/accessibility/regression checks are static
over the shipped frontend files plus Node execution of the pure router
and config validator when Node is available. Gate tests cover the
declared-evidence platform. No secret values are used anywhere.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.ui_shell.catalog import ALL_TOPICS, ROUTES  # noqa: E402
from src.ui_shell.config import UiShellConfig  # noqa: E402
from src.ui_shell.platform import UiShellPlatform  # noqa: E402
from src.ui_shell.store import JsonlStore  # noqa: E402

HTML = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/app.css").read_text(encoding="utf-8")
JS = (ROOT / "frontend/app.js").read_text(encoding="utf-8")


def make_platform(tmp: str) -> UiShellPlatform:
    return UiShellPlatform(
        UiShellConfig(store_path=str(Path(tmp) / "ui_shell.jsonl")),
        store=JsonlStore(str(Path(tmp) / "ui_shell.jsonl")))


def full_payload(**overrides):
    payload = {
        "declared_by": "dev-a",
        "approved_by": "dev-b",
        "declared_at": datetime.now(timezone.utc).isoformat(),
        "validated_issue_101": True,
        "validated_v1_29_contract": True,
        "validated_v1_30_security": True,
        "topics": {topic: "docs/ui/application-shell.md"
                   for topic in ALL_TOPICS},
    }
    payload.update(overrides)
    return payload


class ComponentTests(unittest.TestCase):
    def test_shell_landmarks_and_regions(self):
        for marker in ('class="app-shell"', "<header", "<nav", "<main",
                       'class="status-area"', 'id="page-container"',
                       'id="global-loading"', 'id="global-error"',
                       'id="global-notification"'):
            self.assertIn(marker, HTML)

    def test_design_system_components_present(self):
        for marker in (".button", ".card", ".badge", ".alert",
                       ".status-indicator", ".loading-spinner",
                       ".loading-skeleton"):
            self.assertIn(marker, CSS)
        # Consumes #101 tokens instead of defining a new palette.
        self.assertIn("design-system/tokens.css", HTML)
        self.assertIn("var(--color-bg", CSS)
        self.assertIn("var(--space-4", CSS)

    def test_no_secret_or_credential_handling_in_frontend(self):
        combined = HTML + CSS + JS
        for forbidden in ("localStorage", "sessionStorage",
                          "type=\"password\"", '"Authorization":',
                          "Authorization: Bearer"):
            self.assertNotIn(forbidden, combined)
        self.assertIn("SECRET_KEY_PATTERN", JS)

    def test_config_example_has_no_secret_keys(self):
        config = json.loads(
            (ROOT / "frontend/config.example.json").read_text())
        self.assertEqual(set(config),
                         {"appName", "environment", "apiBaseUrl",
                          "apiTimeoutMs", "apiRetryMaxAttempts", "authMode", "queryMaxLength",
                          "queryRecentLimit", "executionPollIntervalMs",
                          "executionPollMaxAttempts", "tracePollIntervalMs",
                          "tracePollMaxAttempts", "traceMaxEvents",
                          "retrievalMaxItems", "retrievalPageSize",
                          "learningEvolutionMaxEvents",
                          "learningEvolutionContentMaxLength",
                          "retrievalPreviewLength",
                          "retrievalContentMaxLength", "historyPageSize",
                          "historySummaryMaxLength",
                          "historySupportsDateFilter",
                          "historySupportsQuerySearch", "uiRetryMaxAttempts",
                          "uiRetryBaseDelayMs", "uiRetryMaxDelayMs",
                          "systemStatusAutoRefresh",
                          "systemStatusRefreshIntervalMs",
                          "systemStatusRefreshMaxAttempts",
                          "systemStatusDetailMaxLength",
                          "systemStatusMaxComponents",
                          "telemetryEnabled", "telemetrySampleRate",
                          "telemetryBatchSize", "telemetryMaxQueue",
                          "telemetrySlowRequestMs",
                          "telemetrySlowPageMs",
                          "cognitivePollIntervalMs",
                          "cognitivePollMaxAttempts",
                          "cognitiveAnswerMaxLength",
                          "cognitiveSummaryMaxLength",
                          "cognitiveMaxTransitions",
                          "cognitiveMaxMetrics", "flowMaxRetryAttempts",
                          "flowQueryContextMaxLength"})
        self.assertTrue(config["apiBaseUrl"].startswith("/"))


class NavigationTests(unittest.TestCase):
    def test_main_routes_linked(self):
        for route in ROUTES:
            self.assertIn(f'href="#/{route}"', HTML)
            self.assertIn(f'data-route="{route}"', HTML)
            self.assertIn(f'"{route}"', JS)

    def test_fallback_not_found_and_active_state(self):
        self.assertIn("DEFAULT_ROUTE", JS)
        self.assertIn("not-found", JS)
        self.assertIn("Página não encontrada", JS)
        self.assertIn('setAttribute("aria-current", "page")', JS)
        self.assertIn("hashchange", JS)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_router_and_config_under_node(self):
        script = (
            "const m=require(process.argv[1]);"
            "const assert=require('assert');"
            "assert.strictEqual(m.resolveRoute('').name,'query');"
            "assert.strictEqual(m.resolveRoute('#/history').name,'history');"
            "assert.strictEqual(m.resolveRoute('#/nope').name,'not-found');"
            "assert.strictEqual(m.validateConfig({environment:'staging'})"
            ".environment,'staging');"
            "assert.throws(()=>m.validateConfig({apiKey:'x'}));"
            "assert.throws(()=>m.validateConfig("
            "{apiBaseUrl:'http://example.com'}));"
            "assert.throws(()=>m.validateConfig("
            "{apiBaseUrl:'https://user@example.com'}));"
            "console.log('ok');"
        )
        result = subprocess.run(
            ["node", "-e", script, str(ROOT / "frontend/app.js")],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ok", result.stdout)


class LayoutTests(unittest.TestCase):
    def test_responsive_breakpoints_from_101(self):
        for width in ("1024px", "768px", "480px"):
            self.assertIn(f"max-width: {width}", CSS)
        self.assertIn("grid-template-columns: 240px 1fr", CSS)
        self.assertIn('data-open="true"', CSS)

    def test_global_state_mechanisms(self):
        for marker in ("setLoading", "showAlert", "setGlobalStatus",
                       "installErrorBoundary", "unhandledrejection"):
            self.assertIn(marker, JS)


class AccessibilityTests(unittest.TestCase):
    def test_semantic_html_and_labels(self):
        self.assertIn('lang="pt-BR"', HTML)
        self.assertIn('class="skip-link"', HTML)
        self.assertIn('aria-label="Navegação principal"', HTML)
        self.assertIn('aria-live="polite"', HTML)
        self.assertIn('role="alert"', HTML)
        self.assertIn("<noscript>", HTML)

    def test_keyboard_baseline(self):
        self.assertIn(":focus-visible", CSS)
        self.assertIn("--target-min", CSS)
        self.assertIn('event.key === "Escape"', JS)
        self.assertIn("main.focus", JS)
        self.assertIn('aria-expanded', HTML)
        self.assertIn("prefers-reduced-motion", CSS)


class RegressionTests(unittest.TestCase):
    def test_no_html_injection_of_dynamic_data(self):
        self.assertNotIn("innerHTML", JS)
        self.assertIn("textContent", JS)

    def test_no_external_calls_or_assets(self):
        combined = HTML + CSS + JS
        self.assertNotIn('src="http', combined)
        self.assertNotIn('href="http', combined)
        self.assertNotIn("url(http", combined)
        self.assertNotIn("@import", CSS)

    def test_error_boundary_is_safe(self):
        self.assertIn("Algo deu errado na interface", JS)
        self.assertNotIn("error.stack", JS)
        self.assertNotIn("event.message", JS)


class GateTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = make_platform(tmp).gate()
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")
        self.assertEqual(gate["cost"], 0.0)

    def test_full_declaration_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = make_platform(tmp)
            gate = platform.declare(full_payload())
            self.assertTrue(gate["ready"], gate)
            self.assertEqual(gate["covered"], len(ALL_TOPICS))
            # Replay from store keeps the declaration.
            self.assertTrue(make_platform(tmp).gate()["ready"])

    def test_missing_topic_and_validation_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = full_payload(validated_v1_30_security=False)
            del payload["topics"]["error_boundary"]
            gate = make_platform(tmp).declare(payload)
        self.assertFalse(gate["ready"])
        joined = " ".join(gate["blockers"])
        self.assertIn("error_boundary", joined)
        self.assertIn("validated_v1_30_security", joined)

    def test_independent_approval_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = make_platform(tmp).declare(
                full_payload(approved_by="dev-a"))
        self.assertFalse(gate["ready"])

    def test_secret_field_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                make_platform(tmp).declare(
                    full_payload(api_key="fake-value-for-test"))

    def test_unknown_topic_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = full_payload()
            payload["topics"]["invented"] = "docs/x.md"
            with self.assertRaises(ValueError):
                make_platform(tmp).declare(payload)


if __name__ == "__main__":
    unittest.main()
