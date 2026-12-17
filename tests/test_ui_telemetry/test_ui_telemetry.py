"""Tests for UI Performance & Telemetry (issue #115)."""
import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)

from src.ui_telemetry.catalog import ALL_TOPICS  # noqa: E402
from src.ui_telemetry.config import UiTelemetryConfig  # noqa: E402
from src.ui_telemetry.platform import UiTelemetryPlatform  # noqa: E402
from src.ui_telemetry.store import JsonlStore  # noqa: E402

NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)

NODE_SCRIPT = r"""
const assert = require("assert");
const path = require("path");
const root = process.argv[1];
const tel = require(path.join(root, "frontend/telemetry.js"));

// Config: disabled by default, production sampling, secret rejected.
assert.strictEqual(tel.validateConfig({}).enabled, false);
assert.strictEqual(
  tel.validateConfig({enabled: true, environment: "production"})
    .sampleRate, 0.1);
assert.strictEqual(
  tel.validateConfig({enabled: true}).sampleRate, 1);
assert.throws(() => tel.validateConfig({apiKey: "x"}));

// Path normalization: ids, hosts and query strings never survive.
assert.strictEqual(
  tel.normalizePath("/executions/550e8400-e29b-41d4-a716-446655440000/trace?x=1"),
  "/executions/{id}/trace");
assert.strictEqual(tel.normalizePath("https://internal.example/ask"),
  "/ask");
assert.strictEqual(tel.operationFor("POST", "/ask"),
  "query_submission");
assert.strictEqual(tel.operationFor("GET", "/executions/abc-123/memory"),
  "memory");
assert.strictEqual(tel.operationFor("GET", "/executions"), "history");

// Privacy: content fields are dropped by allowlist construction.
const cfg = tel.validateConfig({enabled: true});
const event = tel.sanitizeEvent({
  type: "query_submission", durationMs: 182, query: "segredo do usuário",
  prompt: "raw", response: "raw", token: "sk-1234567890abcdef",
  headers: {authorization: "Bearer x"}, correlationId: "corr-1",
  executionId: "exec-1", path: "/ask",
}, cfg, 1000);
assert.deepStrictEqual(Object.keys(event).sort(), [
  "correlationId", "durationMs", "environment", "executionId",
  "path", "timestamp", "type"]);
assert.strictEqual(JSON.stringify(event).includes("segredo"), false);
assert.strictEqual(tel.sanitizeEvent({type: "nope"}, cfg, 0), null);

function clock() { let t = 1000; return () => (t += 100); }

// Disabled: nothing recorded, diagnostics honest (rates null).
const off = tel.createTelemetry({config: {}, now: clock()});
assert.strictEqual(off.record({type: "page_load", route: "query"}),
  false);
assert.strictEqual(off.diagnostics().rates.errorRate, null);
assert.strictEqual(off.diagnostics().transportConfigured, false);

// API hooks: durations, view mapping, error/timeout/cancelled rates.
const batches = [];
const on = tel.createTelemetry({
  config: {enabled: true, batchSize: 100, thresholds:
    {slowRequestMs: 150, slowPageMs: 150}},
  transport: (batch) => { batches.push(batch); },
  now: clock(), random: () => 0,
});
const hooks = on.apiHooks();
hooks.onRequestStart({method: "POST", path: "/ask",
  correlationId: "c1", executionId: null});
hooks.onRequestEnd({method: "POST", path: "/ask", correlationId: "c1",
  executionId: "exec-9", error: null});
hooks.onRequestStart({method: "GET",
  path: "/executions/exec-9/trace", correlationId: "c2",
  executionId: "exec-9"});
hooks.onRequestEnd({method: "GET", path: "/executions/exec-9/trace",
  correlationId: "c2", executionId: "exec-9",
  error: {kind: "timeout", status: null, message: "interno"}});
hooks.onRequestStart({method: "GET", path: "/executions",
  correlationId: "c3", executionId: null});
hooks.onRequestEnd({method: "GET", path: "/executions",
  correlationId: "c3", executionId: null,
  error: {kind: "cancelled", status: null}});
on.recordRetry({operation: "history"});
const diag = on.diagnostics();
assert.strictEqual(diag.counters.requests, 3);
assert.strictEqual(diag.counters.errors, 2);
assert.strictEqual(diag.counters.timeouts, 1);
assert.strictEqual(diag.counters.cancelled, 1);
assert.strictEqual(diag.rates.errorRate, 2 / 3);
assert.strictEqual(diag.rates.retryRate, 1 / 3);
const queued = batches.flat().concat(on.peekQueue());
assert.ok(queued.some((e) => e.type === "query_submission" &&
  e.executionId === "exec-9" && e.durationMs === 100));
assert.ok(queued.some((e) => e.type === "view_loading" &&
  e.name === "trace" && e.path === "/executions/{id}/trace" &&
  e.errorKind === "timeout"));
assert.strictEqual(JSON.stringify(queued).includes("interno"), false);

// Slow page detection + route transition.
on.recordDuration("route_transition", "history", 5000,
  {route: "history", fromRoute: "query"});
assert.strictEqual(on.diagnostics().counters.slowPages, 1);

// Sampling and queue cap.
const sampled = tel.createTelemetry({
  config: {enabled: true, sampleRate: 0}, random: () => 0.5});
assert.strictEqual(sampled.record({type: "page_load"}), false);
assert.strictEqual(sampled.diagnostics().counters.sampledOut, 1);
const capped = tel.createTelemetry({
  config: {enabled: true, maxQueue: 10, batchSize: 100},
  random: () => 0});
for (let i = 0; i < 12; i += 1) { capped.record({type: "page_load"}); }
assert.strictEqual(capped.peekQueue().length, 10);
assert.strictEqual(capped.diagnostics().counters.droppedQueueFull, 2);

// Startup / resources / web vitals from declared performance entries.
const perf = {
  now: () => 1420,
  getEntriesByType: (kind) => {
    if (kind === "navigation") {
      return [{duration: 1420, domContentLoadedEventEnd: 900,
        loadEventEnd: 1400}];
    }
    if (kind === "paint") {
      return [{name: "first-contentful-paint", startTime: 300}];
    }
    if (kind === "resource") {
      return [{name: "https://x/secret.js", duration: 50},
        {name: "app.css", duration: 30}];
    }
    return [];
  },
};
const perfTel = tel.createTelemetry({
  config: {enabled: true}, random: () => 0});
assert.strictEqual(perfTel.measureStartup(perf), true);
assert.strictEqual(perfTel.collectWebVitals(perf), true);
assert.strictEqual(perfTel.collectResources(perf), true);
const perfEvents = perfTel.peekQueue();
assert.ok(perfEvents.some((e) => e.type === "app_startup" &&
  e.durationMs === 1420));
assert.ok(perfEvents.some((e) => e.type === "web_vital" &&
  e.name === "fcp" && e.value === 300));
assert.ok(perfEvents.some((e) => e.type === "resource" &&
  e.count === 2 && e.durationMs === 80));
assert.strictEqual(JSON.stringify(perfEvents).includes("secret.js"),
  false);

// Failure isolation: throwing transport/clock/random never throw.
const broken = tel.createTelemetry({
  config: {enabled: true, batchSize: 1},
  transport: () => { throw new Error("boom"); },
  now: () => { throw new Error("clock"); },
  random: () => 0,
});
assert.strictEqual(broken.record({type: "page_load"}), true);
const brokenRandom = tel.createTelemetry({
  config: {enabled: true},
  random: () => { throw new Error("rng"); }});
assert.strictEqual(brokenRandom.record({type: "page_load"}), false);
// Batching: reaching batchSize flushes one batch to the transport.
const sent = [];
const batched = tel.createTelemetry({
  config: {enabled: true, batchSize: 2},
  transport: (batch) => { sent.push(batch); },
  random: () => 0});
batched.record({type: "page_load", route: "query"});
batched.record({type: "page_load", route: "history"});
broken.flush().then(async (ok) => {
  assert.strictEqual(ok, false);
  await new Promise((resolve) => setImmediate(resolve));
  assert.ok(broken.diagnostics().counters.flushFailures >= 1);
  await batched.flush();
  assert.strictEqual(sent.length, 1);
  assert.strictEqual(sent[0].length, 2);
  console.log("node-ok");
});
"""


class UiTelemetryNodeTests(unittest.TestCase):
    def test_frontend_layer_under_node(self):
        result = subprocess.run(
            ["node", "-e", NODE_SCRIPT, ROOT],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("node-ok", result.stdout)

    def test_shell_wiring_and_no_unsafe_primitives(self):
        with open(os.path.join(ROOT, "frontend/telemetry.js"),
                  encoding="utf-8") as handle:
            telemetry = handle.read()
        for forbidden in ("innerHTML", "localStorage",
                          "sessionStorage", "fetch("):
            self.assertNotIn(forbidden, telemetry)
        with open(os.path.join(ROOT, "frontend/app.js"),
                  encoding="utf-8") as handle:
            app = handle.read()
        self.assertIn("createTelemetryController", app)
        self.assertIn("telemetryEnabled: false", app)
        self.assertIn("__TELEMETRY_TRANSPORT__", app)
        with open(os.path.join(ROOT, "frontend/index.html"),
                  encoding="utf-8") as handle:
            index = handle.read()
        self.assertLess(index.index('<script src="telemetry.js"'),
                        index.index('<script src="app.js"'))


class UiTelemetryGateTests(unittest.TestCase):
    def platform(self):
        return UiTelemetryPlatform(
            UiTelemetryConfig(store_path=""),
            store=JsonlStore(""))

    def declaration(self, **overrides):
        payload = {
            "declared_by": "dev",
            "approved_by": "reviewer",
            "declared_at": NOW.isoformat(),
            "related_issues": {"issue_103": True, "issue_111": True,
                               "issue_114": True},
            "compatibility": {"v1_29": True, "v1_30": True},
            "topics": {topic: "docs/ui/performance-telemetry.md"
                       for topic in ALL_TOPICS},
        }
        payload.update(overrides)
        return payload

    def test_empty_gate_is_insufficient_data(self):
        gate = self.platform().gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")
        self.assertEqual(gate["cost"], 0.0)

    def test_full_declaration_is_ready(self):
        platform = self.platform()
        platform.declare(self.declaration())
        gate = platform.gate(now=NOW)
        self.assertTrue(gate["ready"], gate["blockers"])
        self.assertEqual(gate["covered"], len(ALL_TOPICS))
        self.assertEqual(len(ALL_TOPICS), 55)

    def test_missing_topic_and_self_approval_block(self):
        platform = self.platform()
        payload = self.declaration(approved_by="dev")
        payload["topics"] = dict(payload["topics"])
        del payload["topics"]["privacy_filtering"]
        platform.declare(payload)
        gate = platform.gate(now=NOW)
        self.assertFalse(gate["ready"])
        self.assertTrue(any("missing topics" in b
                            for b in gate["blockers"]))
        self.assertTrue(any("independent approval" in b
                            for b in gate["blockers"]))

    def test_secret_field_rejected(self):
        platform = self.platform()
        with self.assertRaises(ValueError):
            platform.declare(self.declaration(api_key="x"))


if __name__ == "__main__":
    unittest.main()
