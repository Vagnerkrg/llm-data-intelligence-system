"""Tests for the UI system status dashboard (issue #114)."""
import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)

from src.ui_system_status.catalog import ALL_TOPICS  # noqa: E402
from src.ui_system_status.config import UiSystemStatusConfig  # noqa: E402
from src.ui_system_status.platform import (  # noqa: E402
    UiSystemStatusPlatform)
from src.ui_system_status.store import JsonlStore  # noqa: E402

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)

NODE_SCRIPT = r"""
const assert = require("assert");
const path = require("path");
const root = process.argv[1];
const ss = require(path.join(root, "frontend/system-status.js"));

// Status mapping: unknown is never healthy.
assert.strictEqual(ss.mapStatus("healthy"), "operational");
assert.strictEqual(ss.mapStatus("operational"), "operational");
assert.strictEqual(ss.mapStatus("degraded"), "degraded");
assert.strictEqual(ss.mapStatus("partial"), "degraded");
assert.strictEqual(ss.mapStatus("down"), "unavailable");
assert.strictEqual(ss.mapStatus("maintenance"), "maintenance");
assert.strictEqual(ss.mapStatus("banana"), "unknown");
assert.strictEqual(ss.mapStatus(null), "unknown");
assert.strictEqual(ss.present("healthy").label, "Operacional");

// Config: bounded refresh, secret keys rejected.
const cfg = ss.validateConfig({systemStatusRefreshIntervalMs: 1000});
assert.strictEqual(cfg.refreshIntervalMs, 30000);
assert.throws(() => ss.validateConfig({apiKey: "x"}));

// Model: only declared data; environment allowlist; version pattern.
const config = ss.validateConfig({});
const pub = ss.normalizeModel(
  {status: "healthy", app: "llm", version: "1.5.0",
   environment: "production",
   components: [{id: "api", status: "healthy"}],
   metrics: {active_executions: 3}}, config, false);
assert.strictEqual(pub.overall.status, "operational");
assert.strictEqual(pub.components, null);  // no read scope: hidden
assert.strictEqual(pub.metrics, null);
const bad = ss.normalizeModel(
  {status: "weird", environment: "prod-1.internal",
   version: "v1; rm"}, config, true);
assert.strictEqual(bad.overall.status, "unknown");
assert.strictEqual(bad.environment, null);
assert.strictEqual(bad.version, null);
assert.throws(() => ss.normalizeModel({app: "x"}, config, true));

// Detailed model with sanitization of sensitive operational data.
const detail = ss.normalizeModel({
  status: "degraded", version: "1.5.0", environment: "staging",
  last_checked_at: "2026-12-06T08:00:00Z",
  components: [
    {id: "api", status: "healthy", latency_ms: 182},
    {id: "evolution", status: "degraded",
     detail: "host db.internal ip 10.0.0.5 mail a@b.com"},
    {id: "database", status: "maintenance"}],
  metrics: {api_latency_ms: 182, active_executions: 3,
            recent_failures: 1, uptime_seconds: 3600},
  incidents: [{title: "Latência elevada", status: "degraded"}],
  observability: {error_rate: 0.01, internal_host: "x",
                  note: "ok"},
}, config, true);
assert.strictEqual(detail.components.items.length, 3);
assert.strictEqual(detail.components.items[0].label, "API");
assert.strictEqual(detail.components.items[1].statusLabel, "Degradado");
assert.ok(!detail.components.items[1].detail.includes("db.internal"));
assert.ok(!detail.components.items[1].detail.includes("10.0.0.5"));
assert.ok(!detail.components.items[1].detail.includes("a@b.com"));
assert.strictEqual(detail.metrics.activeExecutions, 3);
assert.strictEqual(detail.incidents[0].title, "Latência elevada");
assert.ok(!JSON.stringify(detail.observability)
  .includes("internal_host"));

// Controller: load, partial on refresh failure, 401 clears details.
(async () => {
  let calls = 0;
  const client = {getSystemStatus: async () => {
    calls += 1;
    if (calls === 2) { throw {kind: "network", status: null}; }
    if (calls === 3) { throw {kind: "authentication", status: 401}; }
    return {status: "healthy", version: "1.5.0",
            environment: "development",
            components: [{id: "api", status: "healthy"}]};
  }};
  const auth = {hasScope: (s) => s === "read"};
  const timers = [];
  const controller = ss.createSystemStatusController({
    config: {}, apiClient: client, auth,
    now: () => new Date("2026-12-06T09:00:00Z"),
    setTimeout: (fn, ms) => { timers.push({fn, ms}); return timers.length; },
    clearTimeout: () => {},
  });
  let state = await controller.load();
  assert.strictEqual(state.viewState, "ready");
  assert.strictEqual(state.model.components.items.length, 1);
  assert.strictEqual(state.lastCheckedAt, "2026-12-06T09:00:00.000Z");
  assert.strictEqual(timers.length, 1);  // auto refresh scheduled
  assert.ok(timers[0].ms >= 10000);
  state = await controller.refresh();
  assert.strictEqual(state.viewState, "partial");
  assert.ok(state.model);  // previous declared data retained
  state = await controller.refresh();
  assert.strictEqual(state.viewState, "error");
  assert.strictEqual(state.model, null);  // 401 clears details
  controller.stop();

  // Unavailable without previous data is distinct from empty/error.
  const down = ss.createSystemStatusController({
    config: {systemStatusAutoRefresh: false},
    apiClient: {getSystemStatus: async () => {
      throw {kind: "infrastructure", status: 503}; }},
    auth: null,
  });
  state = await down.load();
  assert.strictEqual(state.viewState, "unavailable");
  console.log("node-ok");
})().catch((e) => { console.error(e); process.exit(1); });
"""


def platform():
    return UiSystemStatusPlatform(
        UiSystemStatusConfig(store_path=""), store=JsonlStore(""))


def full_payload(**overrides):
    payload = {
        "declared_by": "dev-a", "approved_by": "dev-b",
        "declared_at": NOW.isoformat(),
        "validated_against_backend_contract": True,
        "related_issues": {f"issue_{n}": True
                           for n in (103, 104, 106, 107, 109, 111)},
        "compatibility": {"v1_28": True, "v1_29": True, "v1_30": True},
        "topics": {topic: "docs/ui/system-status.md"
                   for topic in ALL_TOPICS},
    }
    payload.update(overrides)
    return payload


class UiSystemStatusTests(unittest.TestCase):
    def test_js_layer_under_node(self):
        result = subprocess.run(
            ["node", "-e", NODE_SCRIPT, os.path.abspath(ROOT)],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("node-ok", result.stdout)

    def test_shell_wiring_and_accessibility_statics(self):
        def read(*parts):
            with open(os.path.join(ROOT, *parts),
                      encoding="utf-8") as handle:
                return handle.read()
        index = read("frontend", "index.html")
        app = read("frontend", "app.js")
        layer = read("frontend", "system-status.js")
        css = read("frontend", "system-status.css")
        self.assertIn("system-status.js", index)
        self.assertIn("system-status.css", index)
        self.assertLess(index.index('src="states.js"'),
                        index.index('src="system-status.js"'))
        self.assertLess(index.index('src="system-status.js"'),
                        index.index('src="app.js"'))
        self.assertIn("renderSystemStatusPage", app)
        self.assertIn('aria-live', app)
        self.assertIn("getSystemStatus", layer)
        for forbidden in ("innerHTML", "localStorage", "fetch(",
                          "/system/status"):
            self.assertNotIn(forbidden, layer)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn("44px", css)

    def test_empty_gate_is_insufficient_data(self):
        gate = platform().gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")

    def test_full_declaration_ready(self):
        p = platform()
        p.declare(full_payload())
        gate = p.gate(now=NOW)
        self.assertTrue(gate["ready"], gate["blockers"])
        self.assertEqual(gate["covered"], len(ALL_TOPICS))

    def test_missing_topic_and_same_approver_block(self):
        payload = full_payload(approved_by="dev-a")
        payload["topics"] = dict(payload["topics"])
        payload["topics"].pop(ALL_TOPICS[0])
        p = platform()
        p.declare(payload)
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_unvalidated_contract_blocks(self):
        p = platform()
        p.declare(full_payload(
            validated_against_backend_contract=False))
        self.assertFalse(p.gate(now=NOW)["ready"])

    def test_catalog_covers_issue(self):
        self.assertGreaterEqual(len(ALL_TOPICS), 60)
        for topic in ("system_status_page", "unknown_state",
                      "permission_aware_metrics",
                      "internal_hostnames_protected",
                      "automatic_refresh"):
            self.assertIn(topic, ALL_TOPICS)

    def test_secret_field_rejected(self):
        with self.assertRaises(ValueError):
            platform().declare(full_payload(api_key="<redacted>"))


if __name__ == "__main__":
    unittest.main()
