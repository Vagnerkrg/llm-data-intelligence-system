"""Isolated tests for issue #116 (Cognitive Dashboard).

Runs the vanilla JS layer under Node with a fake API client (no
network, no credentials) and exercises the declared-evidence gate.
"""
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

from src.ui_cognitive_dashboard.catalog import ALL_TOPICS  # noqa: E402
from src.ui_cognitive_dashboard.config import (  # noqa: E402
    UiCognitiveDashboardConfig)
from src.ui_cognitive_dashboard.platform import (  # noqa: E402
    UiCognitiveDashboardPlatform)
from src.ui_cognitive_dashboard.store import JsonlStore  # noqa: E402

JS = r"""
const dash = require(process.argv[2]);
const assert = require("assert");
function models(status) {
  const stages = {};
  dash.STAGES.forEach((s, i) => {
    stages[s.id] = { status: i < 2 ? "completed"
      : i === 2 ? "running" : "not_started",
      durationMs: i < 2 ? 120 : null };
  });
  return {
    execution: { executionId: "exec-1", status: status || "running",
      createdAt: "2026-12-06T00:00:00Z", startedAt: null,
      finishedAt: null, durationMs: 1500, correlationId: "corr-1",
      result: { answer: "Resposta declarada." }, error: null },
    cognitive: { executionId: "exec-1",
      executionStatus: status || "running", stages },
    trace: { executionId: "exec-1", status: status || "running",
      events: [
        { stage: "reasoning", status: "completed",
          timestamp: "2026-12-06T00:00:01Z" },
        { stage: "planning", status: "completed",
          timestamp: "2026-12-06T00:00:02Z" },
        { stage: null, status: "running" }],
      errors: [], metrics: [{ name: "latency", value: 42,
        unit: "ms" }, { name: "bad", value: "x" }] },
    memory: { executionId: "exec-1", items: [{ id: "m1" }], total: 4 },
    knowledge: { executionId: "exec-1", items: [], total: 5 },
    learning: { executionId: "exec-1",
      signals: [{ id: "s1" }, { id: "s2" }], outcomes: [{ id: "o1" }] },
    evolution: { executionId: "exec-1", decisions: [{ id: "d1" }],
      adaptations: [{ id: "a1", applied: true },
                    { id: "a2", applied: false }] },
    systemStatus: { status: "healthy", app: "llm",
      version: "1.5.0", environment: "development" },
  };
}
function client(overrides) {
  const m = models();
  const calls = [];
  const api = {};
  const map = { getExecution: "execution",
    getCognitiveState: "cognitive", getExecutionTrace: "trace",
    getMemory: "memory", getKnowledge: "knowledge",
    getLearning: "learning", getEvolution: "evolution",
    getSystemStatus: "systemStatus" };
  Object.keys(map).forEach((name) => {
    api[name] = () => { calls.push(name);
      const o = (overrides || {})[map[name]];
      if (o instanceof Error) { return Promise.reject(o); }
      return Promise.resolve(o || m[map[name]]); };
  });
  api.calls = calls;
  return api;
}
(async () => {
  // Consolidated running dashboard + summaries + transitions.
  let c = dash.createCognitiveDashboardController(
    { apiClient: client(), auth: { hasScope: () => true } });
  let s = await c.load("exec-1");
  assert.strictEqual(s.viewState, "running");
  assert.strictEqual(s.summary.progress.completed, 2);
  assert.strictEqual(s.summary.activeStage.id, "execution");
  assert.strictEqual(s.summary.answer, "Resposta declarada.");
  assert.strictEqual(s.summary.memory.total, 4);
  assert.strictEqual(s.summary.knowledge.total, 5);
  assert.strictEqual(s.summary.learning.signals, 2);
  assert.strictEqual(s.summary.evolution.appliedAdaptations, 1);
  assert.strictEqual(s.summary.trace.transitions.length, 2);
  assert.strictEqual(s.summary.performance.metrics.length, 1);
  assert.strictEqual(s.summary.systemStatus.status, "healthy");
  assert.ok(s.navigation.some((l) => l.href === "#/trace/exec-1"));
  assert.ok(s.navigation.some((l) => l.href === "#/history"));
  c.dispose();

  // Partial: secondary section fails, core data stays.
  const err = new Error("down"); err.status = 503;
  err.kind = "infrastructure";
  c = dash.createCognitiveDashboardController({ apiClient:
    client({ memory: err }), auth: { hasScope: () => true } });
  s = await c.load("exec-1");
  assert.strictEqual(s.viewState, "partial");
  assert.deepStrictEqual(s.partialSections, ["memory"]);
  assert.strictEqual(s.summary.memory, null);
  assert.ok(s.summary.execution);
  c.dispose();

  // 403 anywhere clears everything; no-scope makes no calls.
  const forbidden = new Error("no"); forbidden.status = 403;
  forbidden.kind = "authorization";
  c = dash.createCognitiveDashboardController({ apiClient:
    client({ learning: forbidden }), auth: { hasScope: () => true } });
  s = await c.load("exec-1");
  assert.strictEqual(s.viewState, "error");
  assert.strictEqual(s.summary.execution, null);
  c.dispose();
  const noScopeClient = client();
  c = dash.createCognitiveDashboardController({ apiClient:
    noScopeClient, auth: { hasScope: () => false } });
  s = await c.load("exec-1");
  assert.strictEqual(s.error.key, "authorization");
  assert.strictEqual(noScopeClient.calls.length, 0);
  c.dispose();

  // Completed + secret-like answer is never kept.
  const done = models("completed");
  done.execution.result.answer = "sk-1234567890abcdefghij";
  c = dash.createCognitiveDashboardController({ apiClient:
    client(done), auth: { hasScope: () => true } });
  s = await c.load("exec-1");
  assert.strictEqual(s.viewState, "completed");
  assert.strictEqual(s.summary.answer, null);
  c.dispose();

  // Bounded polling only while non-terminal.
  let timers = [];
  c = dash.createCognitiveDashboardController({
    config: { cognitivePollMaxAttempts: 1 },
    apiClient: client(), auth: { hasScope: () => true },
    setTimeout: (fn) => { timers.push(fn); return timers.length; },
    clearTimeout: () => {} });
  s = await c.load("exec-1");
  assert.strictEqual(s.polling.active, true);
  timers[0]();
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  s = c.getState();
  assert.strictEqual(s.polling.exhausted, true);
  c.dispose();

  // Config rejects secret-like keys.
  assert.throws(() => dash.validateConfig({ apiKey: "x" }));
  console.log("JS_OK");
})().catch((e) => { console.error(e); process.exit(1); });
"""


class CognitiveDashboardTests(unittest.TestCase):
    def test_js_layer_under_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "run.js"
            script.write_text(JS, encoding="utf-8")
            result = subprocess.run(
                ["node", str(script),
                 str(ROOT / "frontend" / "cognitive-dashboard.js")],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("JS_OK", result.stdout)

    def test_shell_wiring_and_safety(self):
        app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
        index = (ROOT / "frontend" / "index.html").read_text(
            encoding="utf-8")
        auth = (ROOT / "frontend" / "auth.js").read_text(encoding="utf-8")
        layer = (ROOT / "frontend" / "cognitive-dashboard.js").read_text(
            encoding="utf-8")
        css = (ROOT / "frontend" / "cognitive-dashboard.css").read_text(
            encoding="utf-8")
        self.assertIn('"cognitive"', app)
        self.assertIn("renderCognitivePage", app)
        self.assertIn('data-route="cognitive"', index)
        self.assertIn("cognitive-dashboard.js", index)
        self.assertIn("cognitive-dashboard.css", index)
        self.assertIn('"cognitive": "read"', auth)
        for forbidden in ("innerHTML", "localStorage", "sessionStorage",
                          "fetch("):
            self.assertNotIn(forbidden, layer)
        self.assertIn("@media (max-width:480px)", css)
        self.assertIn("prefers-reduced-motion", css)
        config = json.loads((ROOT / "frontend" /
                             "config.example.json").read_text())
        self.assertIn("cognitivePollIntervalMs", config)
        self.assertFalse(any("secret" in k or "token" in k
                             for k in config))

    def test_gate_empty_and_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonlStore(str(Path(tmp) / "decl.jsonl"))
            platform = UiCognitiveDashboardPlatform(
                UiCognitiveDashboardConfig(store_path=store.path),
                store=store)
            gate = platform.gate()
            self.assertFalse(gate["ready"])
            self.assertEqual(gate["status"], "insufficient data")
            now = datetime.now(timezone.utc).isoformat()
            gate = platform.declare({
                "declared_by": "dev", "approved_by": "reviewer",
                "declared_at": now,
                "related_issues": {
                    f"issue_{n}": True
                    for n in (105, 106, 107, 108, 109, 110, 114, 115)},
                "compatibility": {f"v1_{n}": True
                                  for n in (27, 28, 29, 30)},
                "topics": {topic: "docs/ui/cognitive-dashboard.md"
                           for topic in ALL_TOPICS},
            })
            self.assertTrue(gate["ready"], gate)
            self.assertEqual(gate["covered"], len(ALL_TOPICS))
            with self.assertRaises(ValueError):
                platform.declare({"api_key": "nope"})


if __name__ == "__main__":
    unittest.main()
