"""Tests for the Cognitive Trace Visualization (issue #107).

Unit/component/integration/ordering/stage-state/error/sensitive-
data/accessibility/regression checks run the shipped frontend
trace layer under Node with fake API clients (no network, no
secret). Gate tests cover the declared-evidence platform.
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

from src.ui_trace.catalog import ALL_TOPICS  # noqa: E402
from src.ui_trace.config import UiTraceConfig  # noqa: E402
from src.ui_trace.platform import UiTracePlatform  # noqa: E402
from src.ui_trace.store import JsonlStore  # noqa: E402

TRACE_JS = (ROOT / "frontend/trace.js").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
TRACE_CSS = (ROOT / "frontend/trace.css").read_text(encoding="utf-8")

NODE_SCRIPT = r"""
const assert = require("assert");
const trace = require(process.argv[2]);

function event(id, stage, type, status, extra) {
  return Object.assign({
    eventId: id,
    executionId: "exec-1",
    eventType: type,
    timestamp: "2026-12-06T08:00:01Z",
    component: stage,
    stage,
    status,
    metadata: {},
  }, extra || {});
}

function model(status, extra) {
  return Object.assign({
    executionId: "exec-1",
    status,
    startedAt: "2026-12-06T08:00:00Z",
    finishedAt: status === "completed"
      ? "2026-12-06T08:00:05Z" : null,
    durationMs: status === "completed" ? 5000 : null,
    correlationId: "corr-1",
    events: [
      event("e1", "reasoning", "reasoning_started", "running"),
      event("e2", "reasoning", "reasoning_completed", "completed",
        { metadata: { duration_ms: 1200, rows: 3,
                      apiKey: "must-not-render",
                      note: "sk-1234567890abcdefghij" } }),
      event("e3", "planning", "planning_completed", "completed"),
      event("e4", "execution", "tool_call", "completed"),
      event("e5", "execution", "tool_result", "completed"),
      event("e6", "evaluation", "evaluation_completed",
        "completed"),
      event("e7", "learning", "learning_signal", "skipped"),
      event("e8", null, "memory_retrieved", "completed"),
      event("e9", null, "governance_decision", "completed"),
    ],
    errors: [],
    metrics: [{ name: "events_total", value: 9, unit: "count",
                timestamp: null, component: null, type: null }],
  }, extra || {});
}

(async () => {
  // Config bounds and secret rejection.
  assert.deepStrictEqual(trace.validateConfig({}), {
    pollIntervalMs: 3000, maxPollAttempts: 40, maxEvents: 500,
  });
  assert.strictEqual(trace.validateConfig({
    tracePollIntervalMs: 10, traceMaxEvents: 2,
  }).pollIntervalMs, 3000);
  assert.strictEqual(trace.validateConfig({
    traceMaxEvents: 2,
  }).maxEvents, 500);
  assert.throws(() => trace.validateConfig({ token: "fake" }));

  // Ordering: backend order preserved exactly, never re-sorted.
  const normalized = trace.normalizeTraceModel(
    model("completed"), "exec-1", 500);
  assert.deepStrictEqual(
    normalized.events.map((e) => e.eventId),
    ["e1", "e2", "e3", "e4", "e5", "e6", "e7", "e8", "e9"]);
  assert.deepStrictEqual(
    normalized.events.map((e) => e.sequence),
    [1, 2, 3, 4, 5, 6, 7, 8, 9]);

  // Stage grouping + states + categories.
  const groups = trace.groupEvents(normalized.events);
  assert.deepStrictEqual(groups.slice(0, 6).map((g) => g.id),
    ["reasoning", "planning", "execution", "evaluation",
     "learning", "evolution"]);
  assert.strictEqual(groups[0].state, "active");
  assert.strictEqual(groups[1].state, "done");
  assert.strictEqual(groups[4].state, "skipped");
  assert.strictEqual(groups[5].state, "pending");
  assert.strictEqual(groups[5].events.length, 0);
  const counts = trace.categoryCounts(normalized.events);
  assert.strictEqual(counts.tool, 2);
  assert.strictEqual(counts.memory, 1);
  assert.strictEqual(counts.governance, 1);
  assert.strictEqual(trace.activeEvent(normalized.events).eventId,
    "e1");
  assert.strictEqual(trace.eventState(
    { status: null, eventType: "stage_failed" }), "failed");
  assert.strictEqual(trace.eventState(
    { status: null, eventType: "mystery" }), "unknown");

  // Sensitive data: secret keys/values never become entries.
  const rendered = JSON.stringify(normalized.events[1]
    .metadataEntries);
  assert.ok(!rendered.includes("must-not-render"));
  assert.ok(!rendered.includes("sk-1234567890"));
  assert.ok(rendered.includes("rows"));
  assert.strictEqual(normalized.events[1].durationMs, 1200);
  assert.strictEqual(normalized.events[0].durationMs, null);
  assert.strictEqual(trace.formatDuration(1200), "1,20 s");
  assert.ok(trace.formatTimestamp("2026-12-06T08:00:01Z"));
  assert.strictEqual(trace.formatTimestamp("invalid"), null);

  // Truncation declared for very large traces.
  const many = model("completed", {
    events: Array.from({ length: 30 }, (_, i) =>
      event("m" + i, "execution", "step_completed", "completed")),
  });
  const capped = trace.normalizeTraceModel(many, "exec-1", 10);
  assert.strictEqual(capped.events.length, 10);
  assert.strictEqual(capped.totalEvents, 30);
  assert.strictEqual(capped.truncated, true);

  // Completed integration: selection/expansion, no polling.
  const calls = [];
  let timers = 0;
  const completed = trace.createTraceController({
    apiClient: {
      getExecutionTrace: async (id) => {
        calls.push(id);
        return model("completed");
      },
    },
    auth: { hasScope: (scope) => scope === "read" },
    setTimeout: () => { timers += 1; return timers; },
    clearTimeout: () => {},
  });
  let state = await completed.load("exec-1");
  assert.strictEqual(state.viewState, "ready");
  assert.strictEqual(state.correlationId, "corr-1");
  assert.strictEqual(state.polling.active, false);
  assert.strictEqual(timers, 0);
  state = completed.select("e4");
  assert.strictEqual(state.selectedEvent.eventId, "e4");
  assert.strictEqual(state.expandedKeys.e4, true);
  state = completed.toggleEvent("e4");
  assert.strictEqual(state.expandedKeys.e4, undefined);
  state = completed.toggleGroup("reasoning");
  assert.strictEqual(state.collapsedGroups.reasoning, true);
  state = completed.expandAll();
  assert.strictEqual(Object.keys(state.expandedKeys).length, 9);
  assert.deepStrictEqual(state.collapsedGroups, {});
  state = completed.collapseAll();
  assert.deepStrictEqual(state.expandedKeys, {});

  // Empty + partial (errors) + unknown status.
  const empty = trace.createTraceController({
    apiClient: { getExecutionTrace: async () =>
      model("completed", { events: [], metrics: [] }) },
  });
  assert.strictEqual((await empty.load("exec-1")).viewState,
    "empty");
  const partial = trace.createTraceController({
    apiClient: { getExecutionTrace: async () =>
      model("failed", { errors: [{
        errorId: "err-1", executionId: "exec-1",
        timestamp: "2026-12-06T08:00:04Z", component: "execution",
        stage: "execution", severity: "high",
        errorType: "TOOL_ERROR",
        message: "internal stack detail",
        recoverable: false, metadata: {},
      }] }) },
  });
  state = await partial.load("exec-1");
  assert.strictEqual(state.viewState, "partial");
  assert.ok(!JSON.stringify(state.errors)
    .includes("internal stack detail"));
  const unknown = trace.createTraceController({
    apiClient: { getExecutionTrace: async () =>
      model("mystery") },
  });
  assert.strictEqual((await unknown.load("exec-1")).viewState,
    "unknown");

  // Authorization reflected before any API call.
  let deniedCalls = 0;
  const denied = trace.createTraceController({
    apiClient: { getExecutionTrace: async () => {
      deniedCalls += 1; return model("completed");
    } },
    auth: { hasScope: () => false },
  });
  state = await denied.load("exec-1");
  assert.strictEqual(state.viewState, "error");
  assert.strictEqual(state.error.key, "authorization");
  assert.strictEqual(deniedCalls, 0);

  // 401/403/404/unavailable mapping clears or classifies data.
  for (const [status, view] of [[401, "error"], [403, "error"],
                                [404, "not_found"],
                                [503, "unavailable"]]) {
    const failing = trace.createTraceController({
      apiClient: { getExecutionTrace: async () => {
        throw { status, kind: "x", correlationId: "corr-9" };
      } },
    });
    state = await failing.load("exec-1");
    assert.strictEqual(state.viewState, view);
    assert.strictEqual(state.trace, null);
    assert.strictEqual(state.error.correlationId, "corr-9");
  }

  // Incremental polling: bounded, preserves selection, stops on
  // terminal status.
  const scheduled = [];
  let responses = [
    model("running"),
    model("running", { events: model("running").events.concat([
      event("e10", "evolution", "evolution_decision",
        "completed")]) }),
    model("completed"),
  ];
  const polling = trace.createTraceController({
    config: { tracePollIntervalMs: 1000, tracePollMaxAttempts: 5 },
    apiClient: { getExecutionTrace: async () =>
      responses.shift() || model("completed") },
    setTimeout: (fn) => { scheduled.push(fn); return scheduled.length; },
    clearTimeout: () => {},
  });
  state = await polling.load("exec-1");
  assert.strictEqual(state.polling.active, true);
  polling.select("e2");
  scheduled.shift()();
  await new Promise((resolve) => setTimeout(resolve, 0));
  state = polling.getState();
  assert.strictEqual(state.totalEvents, 10);
  assert.strictEqual(state.selectedKey, "e2");
  assert.strictEqual(state.polling.active, true);
  scheduled.shift()();
  await new Promise((resolve) => setTimeout(resolve, 0));
  state = polling.getState();
  assert.strictEqual(state.status, "completed");
  assert.strictEqual(state.polling.active, false);
  assert.strictEqual(scheduled.length, 0);

  // Contract mismatch is an error, never guessed data.
  const contract = trace.createTraceController({
    apiClient: { getExecutionTrace: async () =>
      model("completed", { executionId: "other" }) },
  });
  state = await contract.load("exec-1");
  assert.strictEqual(state.viewState, "error");
  assert.strictEqual(state.error.key, "contract");

  console.log("trace node checks ok");
})().catch((error) => { console.error(error); process.exit(1); });
"""


class TraceFrontendTests(unittest.TestCase):
    def test_node_trace_layer(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "check.js"
            script.write_text(NODE_SCRIPT, encoding="utf-8")
            result = subprocess.run(
                [node, str(script),
                 str(ROOT / "frontend/trace.js")],
                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("trace node checks ok", result.stdout)

    def test_shell_wiring_and_accessibility(self):
        self.assertIn('src="trace.js"', INDEX)
        self.assertIn('href="trace.css"', INDEX)
        self.assertLess(INDEX.index('src="execution.js"'),
                        INDEX.index('src="trace.js"'))
        self.assertLess(INDEX.index('src="trace.js"'),
                        INDEX.index('src="app.js"'))
        for marker in (
                "renderTracePage", "renderTraceView",
                "createTraceController", "trace-view",
                "aria-expanded", "aria-current",
                "Voltar ao dashboard", "Detalhes do evento",
                "Metadata (sanitizada)"):
            self.assertIn(marker, APP_JS)
        # No direct fetch / storage / innerHTML in the trace layer.
        for forbidden in ("fetch(", "localStorage", "sessionStorage",
                          "innerHTML"):
            self.assertNotIn(forbidden, TRACE_JS)
        self.assertIn("prefers-reduced-motion", TRACE_CSS)
        self.assertIn("max-width: 480px", TRACE_CSS)
        self.assertIn("--target-min", TRACE_CSS)

    def test_config_example_has_no_secrets(self):
        config = json.loads(
            (ROOT / "frontend/config.example.json").read_text(
                encoding="utf-8"))
        self.assertEqual(config["traceMaxEvents"], 500)
        for key in config:
            self.assertNotRegex(
                key, r"(?i)(secret|password|token|api[_-]?key)")


class TraceGateTests(unittest.TestCase):
    def _platform(self, tmp):
        return UiTracePlatform(
            UiTraceConfig(store_path=str(Path(tmp) / "gate.jsonl")),
            store=JsonlStore(str(Path(tmp) / "gate.jsonl")))

    def test_empty_gate_is_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = self._platform(tmp).gate()
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")
        self.assertEqual(gate["cost"], 0.0)

    def test_full_declaration_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = self._platform(tmp)
            gate = platform.declare({
                "declared_by": "dev",
                "approved_by": "reviewer",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "validated_issue_103": True,
                "validated_issue_106": True,
                "validated_v1_28_contract": True,
                "validated_v1_29_contract": True,
                "validated_v1_30_security": True,
                "topics": {topic: "docs/ui/cognitive-trace.md"
                           for topic in ALL_TOPICS},
            })
        self.assertTrue(gate["ready"], gate)
        self.assertEqual(gate["covered"], len(ALL_TOPICS))

    def test_same_approver_and_secret_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = self._platform(tmp)
            gate = platform.declare({
                "declared_by": "dev",
                "approved_by": "dev",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "topics": {},
            })
            self.assertFalse(gate["ready"])
            with self.assertRaises(ValueError):
                platform.declare({"api_key": "fake", "topics": {}})


if __name__ == "__main__":
    unittest.main()
