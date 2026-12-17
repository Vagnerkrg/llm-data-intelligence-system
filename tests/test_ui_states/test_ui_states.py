"""Tests for UI Error & Loading States (#111): JS layer under Node
(state machine, error mapping, bounded retry, sanitization) plus
shell wiring/accessibility statics and the declared-evidence gate."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.ui_states.catalog import ALL_TOPICS, VIEW_STATES  # noqa: E402
from src.ui_states.config import UiStatesConfig  # noqa: E402
from src.ui_states.platform import UiStatesPlatform, VALIDATIONS  # noqa: E402
from src.ui_states.store import JsonlStore  # noqa: E402

NODE_SCRIPT = r"""
const assert = require("assert");
const ui = require(process.argv[1]);

// State model + transitions
assert.deepStrictEqual(ui.UI_STATES, ["idle","loading","success",
  "empty","partial","unavailable","error","retry","timeout",
  "cancelled"]);
assert.ok(ui.canTransition("idle", "loading"));
assert.ok(ui.canTransition("loading", "partial"));
assert.ok(ui.canTransition("error", "retry"));
assert.ok(ui.canTransition("retry", "loading"));
assert.ok(!ui.canTransition("idle", "success"));
assert.ok(!ui.canTransition("success", "retry"));

// HTTP/API error mapping: distinct, safe, fixed copy
const cases = [[400,"validation"],[422,"validation"],
  [401,"authentication"],[403,"authorization"],[404,"not_found"],
  [429,"rate_limited"],[500,"server"],[503,"server"]];
for (const [status, category] of cases) {
  const d = ui.mapError({status, message: "internal detail xyz",
    stack: "at secret place", correlationId: "corr-1"});
  assert.strictEqual(d.category, category, status);
  assert.ok(!d.message.includes("internal"), status);
  assert.ok(!d.title.includes("secret"), status);
  assert.strictEqual(d.correlationId, "corr-1");
}
assert.notStrictEqual(ui.mapError({status:401}).title,
  ui.mapError({status:403}).title);
assert.strictEqual(ui.mapError({code:"TIMEOUT"}).state, "timeout");
assert.notStrictEqual(ui.mapError({code:"TIMEOUT"}).category,
  ui.mapError({status:500}).category);
assert.strictEqual(ui.mapError({code:"NETWORK"}).state, "unavailable");
assert.strictEqual(ui.mapError(new TypeError("fetch failed")).category,
  "network");
assert.strictEqual(ui.mapError({name:"AbortError"}).state, "cancelled");
assert.strictEqual(
  ui.mapError({code:"EXECUTIONS_LIST_UNSUPPORTED"}).state,
  "unavailable");
assert.strictEqual(ui.mapError({status:500,
  correlationId:"bad id with spaces"}).correlationId, null);
assert.strictEqual(ui.mapError(null).category, "unknown");

// Sanitization
assert.strictEqual(ui.sanitizeLabel("api_key=abc"), null);
assert.strictEqual(ui.sanitizeLabel("Bearer abc"), null);
assert.strictEqual(ui.sanitizeLabel("  ok label "), "ok label");
assert.strictEqual(ui.sanitizeLabel(42), null);

// Bounded retry policy
const policy = ui.createRetryPolicy(
  {maxAttempts: 99, baseDelayMs: 1000, maxDelayMs: 2500});
assert.strictEqual(policy.maxAttempts, 5);
assert.strictEqual(policy.delayFor(1), 1000);
assert.strictEqual(policy.delayFor(2), 2000);
assert.strictEqual(policy.delayFor(3), 2500);
assert.ok(policy.shouldRetry(ui.mapError({status:503}), 1));
assert.ok(!policy.shouldRetry(ui.mapError({status:403}), 1));
assert.ok(!policy.shouldRetry(ui.mapError({status:503}), 5));

// Region lifecycle: empty != error != unavailable; partial keeps data
let region = ui.createRegion({retry:{maxAttempts:2, baseDelayMs:10}});
region.startLoading();
assert.strictEqual(region.succeed(false).state, "empty");
region.startLoading();
assert.strictEqual(region.succeed(true).state, "success");
region.startLoading();
let snap = region.fail({status:503});
assert.strictEqual(snap.state, "partial");
assert.strictEqual(snap.hasData, true);

region = ui.createRegion({retry:{maxAttempts:2, baseDelayMs:10}});
region.startLoading();
snap = region.fail({status:500});
assert.strictEqual(snap.state, "error");
assert.strictEqual(region.beginRetry(), 10);
assert.strictEqual(region.getState().state, "retry");
region.startLoading();
region.fail({status:500});
assert.strictEqual(region.beginRetry(), null); // budget exhausted

region = ui.createRegion();
region.startLoading();
assert.strictEqual(region.markUnavailable().state, "unavailable");
region.startLoading();
assert.strictEqual(region.cancel().state, "cancelled");
assert.throws(() => ui.createRegion().succeed(true),
  /transição de estado inválida/);

// Non-retryable never retries
region = ui.createRegion();
region.startLoading();
region.fail({status:403});
assert.strictEqual(region.beginRetry(), null);


// API Client (#103) kinds/codes map onto the same safe categories
assert.strictEqual(ui.mapError({kind:"rate_limit"}).category,
  "rate_limited");
assert.strictEqual(ui.mapError({kind:"infrastructure"}).category,
  "server");
assert.strictEqual(ui.mapError({kind:"timeout", status:504}).state,
  "timeout");
assert.strictEqual(ui.mapError({code:"REQUEST_TIMEOUT"}).state,
  "timeout");
assert.strictEqual(ui.mapError({code:"REQUEST_CANCELLED"}).state,
  "cancelled");
assert.strictEqual(ui.mapError({code:"NETWORK_ERROR"}).category,
  "network");
assert.strictEqual(ui.mapError({code:"TRANSPORT_UNAVAILABLE"}).state,
  "unavailable");
assert.strictEqual(ui.mapError({status:408}).state, "timeout");

// View vocabularies (#105-#110) map onto one model; unknown fails closed
assert.strictEqual(ui.mapViewState("ready"), "success");
assert.strictEqual(ui.mapViewState("processing"), "loading");
assert.strictEqual(ui.mapViewState("not_found"), "unavailable");
assert.strictEqual(ui.mapViewState("whatever"), "error");
assert.deepStrictEqual(ui.INTEGRATION_SURFACES,
  ["shell","api_client","query","execution","trace","memory",
   "knowledge","learning","evolution","history"]);

// Config: bounded retry, secret-like keys rejected
assert.deepStrictEqual(ui.validateConfig({uiRetryMaxAttempts: 9}),
  {retryMaxAttempts: 3, retryBaseDelayMs: 1000,
   retryMaxDelayMs: 15000});
assert.strictEqual(ui.validateConfig({uiRetryMaxAttempts: 5})
  .retryMaxAttempts, 5);
assert.throws(() => ui.validateConfig({apiKey: "x"}));
assert.strictEqual(ui.sanitizeLabel("contato a@b.com"), null);

// Accessible components render with a minimal fake DOM
class FakeNode {
  constructor(tag) { this.tag = tag; this.children = [];
    this.attrs = {}; this.className = ""; this.textContent = ""; }
  setAttribute(k, v) { this.attrs[k] = v; }
  appendChild(c) { this.children.push(c); return c; }
  addEventListener(k, fn) { this["on_" + k] = fn; }
}
global.document = { createElement: (tag) => new FakeNode(tag) };
const loading = ui.renderState({state: "loading", attempt: 0,
  maxAttempts: 3, error: null}, {});
assert.strictEqual(loading.attrs.role, "status");
assert.strictEqual(loading.attrs["aria-busy"], "true");
assert.ok(loading.children.some(
  (c) => c.className === "ui-state-skeleton"));
let retried = 0;
const errBox = ui.renderState({state: "error", attempt: 1,
  maxAttempts: 3, error: ui.mapError({status: 503,
    correlationId: "corr-9"})}, {onRetry: () => { retried += 1; }});
assert.strictEqual(errBox.attrs.role, "alert");
const retryBtn = errBox.children.find((c) => c.tag === "button");
assert.ok(retryBtn); retryBtn.on_click();
assert.strictEqual(retried, 1);
assert.ok(JSON.stringify(errBox).includes("corr-9"));
assert.ok(JSON.stringify(errBox).includes("Tentativa 1 de 3"));
// Exhausted / non-retryable: no retry button is offered.
const exhausted = ui.renderState({state: "error", attempt: 3,
  maxAttempts: 3, error: ui.mapError({status: 503})},
  {onRetry: () => { retried += 1; }});
assert.ok(!exhausted.children.some((c) => c.tag === "button"));
const denied = ui.renderState({state: "error", attempt: 0,
  maxAttempts: 3, error: ui.mapError({status: 403})},
  {onRetry: () => { retried += 1; }});
assert.ok(!denied.children.some((c) => c.tag === "button"));
for (const [state, cls] of [["empty","ui-state--empty"],
    ["partial","ui-state--partial"],
    ["unavailable","ui-state--unavailable"],
    ["timeout","ui-state--timeout"],
    ["cancelled","ui-state--cancelled"]]) {
  const box = ui.renderState({state, attempt: 0, maxAttempts: 3,
    error: null}, {});
  assert.ok(box.className.includes(cls), state);
}
assert.strictEqual(ui.renderState({state: "success"}, {}), null);
assert.strictEqual(ui.renderState({state: "idle"}, {}), null);

console.log("node-ok");
"""


class UiStatesJsTest(unittest.TestCase):
    def test_js_layer_under_node(self):
        result = subprocess.run(
            ["node", "-e", NODE_SCRIPT,
             str(ROOT / "frontend" / "states.js")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("node-ok", result.stdout)

    def test_shell_wiring_and_accessibility_statics(self):
        index = (ROOT / "frontend" / "index.html").read_text()
        app = (ROOT / "frontend" / "app.js").read_text()
        layer = (ROOT / "frontend" / "states.js").read_text()
        css = (ROOT / "frontend" / "states.css").read_text()
        self.assertIn("states.css", index)
        self.assertLess(index.index('src="states.js"'),
                        index.index('src="app.js"'))
        self.assertIn("installGlobalErrorBoundary", app)
        self.assertIn("mapError", app)
        self.assertIn("uiRetryMaxAttempts", app)
        self.assertIn("createUiStatesLayer", app)
        self.assertIn("data-ui-state", app)
        self.assertIn("LlmStates", app)
        for marker in ('"alert"', 'aria-live', "aria-busy",
                       "textContent", "prefers-reduced-motion"):
            self.assertIn(marker, layer + css)
        self.assertNotIn("innerHTML", layer)
        self.assertNotIn("localStorage", layer)
        self.assertNotIn("fetch(", layer)
        config = json.loads(
            (ROOT / "frontend" / "config.example.json").read_text())
        self.assertEqual(config["uiRetryMaxAttempts"], 3)
        self.assertEqual(config["uiRetryBaseDelayMs"], 1000)
        self.assertEqual(config["uiRetryMaxDelayMs"], 15000)


class UiStatesGateTest(unittest.TestCase):
    def _platform(self, tmp):
        return UiStatesPlatform(
            UiStatesConfig(store_path=str(Path(tmp) / "s.jsonl")),
            store=JsonlStore(str(Path(tmp) / "s.jsonl")))

    def test_empty_is_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = self._platform(tmp).gate()
            self.assertFalse(gate["ready"])
            self.assertEqual(gate["status"], "insufficient data")
            self.assertEqual(gate["cost"], 0.0)

    def test_full_declaration_ready_and_secret_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = self._platform(tmp)
            payload = {
                "declared_by": "a", "approved_by": "b",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "topics": {t: "docs/ui/error-loading-states.md"
                           for t in ALL_TOPICS},
            }
            payload.update({name: True for name in VALIDATIONS})
            gate = platform.declare(payload)
            self.assertTrue(gate["ready"], gate)
            self.assertEqual(gate["required"], len(ALL_TOPICS))
            self.assertEqual(len(VIEW_STATES), 10)
            with self.assertRaises(ValueError):
                platform.declare({"api_key": "nope"})


if __name__ == "__main__":
    unittest.main()
