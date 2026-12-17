"""Tests for the Execution Dashboard (issue #106).

Unit/component/integration/state/polling/error/accessibility/
regression checks run the shipped frontend execution layer under
Node with fake API clients (no network, no secret). Gate tests
cover the declared-evidence platform.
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

from src.ui_execution.catalog import ALL_TOPICS  # noqa: E402
from src.ui_execution.config import UiExecutionConfig  # noqa: E402
from src.ui_execution.platform import UiExecutionPlatform  # noqa: E402
from src.ui_execution.store import JsonlStore  # noqa: E402

EXECUTION_JS = (ROOT / "frontend/execution.js").read_text(
    encoding="utf-8")
APP_JS = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
EXECUTION_CSS = (ROOT / "frontend/execution.css").read_text(
    encoding="utf-8")

NODE_SCRIPT = r"""
const assert = require("assert");
const execution = require(process.argv[2]);

function stages(statuses) {
  const result = {};
  execution.COGNITIVE_STAGES.forEach((stage, index) => {
    result[stage.id] = {
      status: statuses[index] || "not_started",
      durationMs: index === 0 ? 1200 : null,
    };
  });
  return result;
}

function model(id, status, extra) {
  return Object.assign({
    executionId: id,
    status,
    createdAt: "2026-12-06T08:00:00Z",
    startedAt: "2026-12-06T08:00:01Z",
    finishedAt: status === "completed"
      ? "2026-12-06T08:00:03Z" : null,
    durationMs: status === "completed" ? 4820 : null,
    correlationId: "corr-1",
    metadata: {
      source: "ui",
      nested: { rows: 3 },
      apiKey: "must-not-render",
      note: "sk-12345678901234567890",
    },
    result: status === "completed" ? {
      answer: "Resposta final",
      data: {},
      metadata: { model: "declared" },
    } : null,
    error: status === "failed" ? {
      code: "EXECUTION_FAILED",
      message: "internal stack detail",
      details: { secret: "nope" },
    } : null,
  }, extra || {});
}

(async () => {
  // Config bounds and secret rejection.
  assert.deepStrictEqual(execution.validateConfig({}), {
    pollIntervalMs: 3000, maxPollAttempts: 40,
  });
  assert.strictEqual(execution.validateConfig({
    executionPollIntervalMs: 1000,
    executionPollMaxAttempts: 2,
  }).maxPollAttempts, 2);
  assert.strictEqual(execution.validateConfig({
    executionPollIntervalMs: 10,
  }).pollIntervalMs, 3000);
  assert.throws(() => execution.validateConfig({ token: "fake" }));

  // Status/lifecycle/stage/progress/format helpers.
  assert.strictEqual(execution.statusView("running").label,
    "Em execução");
  assert.strictEqual(execution.statusView("mystery").status,
    "unknown");
  assert.deepStrictEqual(
    execution.lifecycleState("pending").map((s) => s.state),
    ["done", "pending", "pending"]);
  assert.deepStrictEqual(
    execution.lifecycleState("completed").map((s) => s.state),
    ["done", "done", "done"]);
  assert.deepStrictEqual(
    execution.lifecycleState("timeout").map((s) => s.state),
    ["done", "done", "failed"]);
  const views = execution.cognitiveStageViews({
    stages: stages(["completed", "running"]),
  });
  assert.strictEqual(views[0].state, "done");
  assert.strictEqual(views[1].state, "active");
  assert.strictEqual(execution.progressFromStages(views).completed, 1);
  assert.strictEqual(execution.progressFromStages([]), null);
  assert.strictEqual(execution.formatDuration(4820), "4,82 s");
  assert.strictEqual(execution.formatDuration(null), null);
  assert.ok(execution.formatTimestamp("2026-12-06T08:00:00Z"));
  assert.strictEqual(execution.formatTimestamp("invalid"), null);
  assert.deepStrictEqual(
    execution.navigationLinks("exec 1"), []);
  assert.strictEqual(
    execution.navigationLinks("exec-1")[0].href,
    "#/trace/exec-1");

  // Metadata sanitization: secret keys/values never become entries.
  const entries = execution.metadataEntries(model("e", "completed")
    .metadata);
  const rendered = JSON.stringify(entries);
  assert.ok(!rendered.includes("must-not-render"));
  assert.ok(!rendered.includes("sk-12345678901234567890"));
  assert.ok(rendered.includes("nested.rows"));

  // Completed integration: execution then cognitive state, answer,
  // progress, navigation, no polling on terminal state.
  const calls = [];
  let timers = 0;
  const completed = execution.createExecutionController({
    apiClient: {
      getExecution: async (id) => {
        calls.push(["execution", id]);
        return model(id, "completed");
      },
      getCognitiveState: async (id) => {
        calls.push(["cognitive", id]);
        return {
          executionId: id,
          executionStatus: "completed",
          stages: stages(Array(9).fill("completed")),
        };
      },
    },
    auth: { hasScope: (scope) => scope === "read" },
    setTimeout: () => { timers += 1; return timers; },
    clearTimeout: () => {},
  });
  let state = await completed.load("exec-1");
  assert.strictEqual(state.viewState, "completed");
  assert.strictEqual(state.answer, "Resposta final");
  assert.strictEqual(state.progress.percent, 100);
  assert.strictEqual(state.navigation.length, 5);
  assert.strictEqual(state.polling.active, false);
  assert.strictEqual(timers, 0);
  assert.deepStrictEqual(calls, [
    ["execution", "exec-1"], ["cognitive", "exec-1"],
  ]);

  // Partial: execution succeeds, cognitive state unavailable.
  const partial = execution.createExecutionController({
    apiClient: {
      getExecution: async (id) => model(id, "running"),
      getCognitiveState: async () => { throw { status: 503 }; },
    },
    setTimeout: () => 1,
    clearTimeout: () => {},
  });
  state = await partial.load("exec-2");
  assert.strictEqual(state.viewState, "partial");
  assert.strictEqual(state.execution.status, "running");
  assert.strictEqual(state.progress, null);
  assert.strictEqual(state.cognitiveError.key, "unavailable");
  partial.stop();

  // Bounded polling: running -> completed, stops on terminal.
  let pollCallback = null;
  let executionReads = 0;
  const polling = execution.createExecutionController({
    config: {
      executionPollIntervalMs: 1000,
      executionPollMaxAttempts: 2,
    },
    apiClient: {
      getExecution: async (id) => {
        executionReads += 1;
        return model(id, executionReads === 1
          ? "running" : "completed");
      },
      getCognitiveState: async (id) => ({
        executionId: id,
        executionStatus: executionReads === 1
          ? "running" : "completed",
        stages: stages(executionReads === 1
          ? ["completed", "running"]
          : Array(9).fill("completed")),
      }),
    },
    setTimeout: (callback) => { pollCallback = callback; return 7; },
    clearTimeout: () => { pollCallback = null; },
  });
  state = await polling.load("exec-3");
  assert.strictEqual(state.viewState, "running");
  assert.strictEqual(state.polling.active, true);
  assert.ok(pollCallback);
  pollCallback();
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
  state = polling.getState();
  assert.strictEqual(state.viewState, "completed");
  assert.strictEqual(state.polling.attempts, 1);
  assert.strictEqual(state.polling.active, false);

  // Polling budget exhausted without inventing a terminal state.
  let exhaustedCallback = null;
  const exhausted = execution.createExecutionController({
    config: {
      executionPollIntervalMs: 1000,
      executionPollMaxAttempts: 1,
    },
    apiClient: {
      getExecution: async (id) => model(id, "running"),
      getCognitiveState: async (id) => ({
        executionId: id, executionStatus: "running",
        stages: stages(["running"]),
      }),
    },
    setTimeout: (callback) => {
      exhaustedCallback = callback; return 8;
    },
    clearTimeout: () => {},
  });
  await exhausted.load("exec-4");
  exhaustedCallback();
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
  state = exhausted.getState();
  assert.strictEqual(state.viewState, "running");
  assert.strictEqual(state.polling.exhausted, true);
  assert.strictEqual(state.polling.active, false);

  // Manual refresh rereads and resets polling budget.
  state = await exhausted.refresh();
  assert.strictEqual(state.polling.attempts, 0);
  assert.strictEqual(state.polling.active, true);
  exhausted.stop();
  assert.strictEqual(exhausted.getState().polling.active, false);

  // Authorization reflected before any API call.
  const forbidden = execution.createExecutionController({
    apiClient: {
      getExecution: async () => { throw new Error("called"); },
    },
    auth: { hasScope: () => false },
  });
  state = await forbidden.load("exec-5");
  assert.strictEqual(state.viewState, "error");
  assert.strictEqual(state.error.key, "authorization");

  // Error states are distinct and sanitized.
  for (const [error, viewState, key] of [
    [{ status: 401, message: "stack" }, "error", "authentication"],
    [{ status: 403 }, "error", "authorization"],
    [{ status: 404 }, "not_found", "not_found"],
    [{ status: 503 }, "unavailable", "unavailable"],
    [{ kind: "network" }, "unavailable", "network"],
    [{ kind: "timeout" }, "timeout", "timeout"],
    [{ status: 500, message: "stack secret" }, "error", "server"],
    [{ kind: "contract" }, "error", "contract"],
  ]) {
    const failing = execution.createExecutionController({
      apiClient: {
        getExecution: async () => { throw error; },
        getCognitiveState: async () => {
          throw new Error("must not be called");
        },
      },
    });
    state = await failing.load("exec-error");
    assert.strictEqual(state.viewState, viewState);
    assert.strictEqual(state.error.key, key);
    assert.ok(!state.error.message.includes("stack"));
    assert.ok(!state.error.message.includes("secret"));
  }

  // Failed/timeout/unknown execution statuses.
  for (const [status, viewState] of [
    ["failed", "failed"],
    ["timeout", "timeout"],
    ["cancelled", "failed"],
    ["future-status", "unknown"],
  ]) {
    const controller = execution.createExecutionController({
      apiClient: {
        getExecution: async (id) => model(id, status),
        getCognitiveState: async (id) => ({
          executionId: id, executionStatus: status,
          stages: stages([]),
        }),
      },
      setTimeout: () => 1,
      clearTimeout: () => {},
    });
    state = await controller.load("exec-state");
    assert.strictEqual(state.viewState, viewState);
    assert.strictEqual(state.polling.active, false);
    if (status === "failed") {
      assert.strictEqual(state.execution.error.code,
        "EXECUTION_FAILED");
      assert.ok(!JSON.stringify(state.execution)
        .includes("internal stack detail"));
    }
  }

  // Contract mismatch is an error, never displayed as data.
  const mismatch = execution.createExecutionController({
    apiClient: {
      getExecution: async () => model("other", "completed"),
      getCognitiveState: async () => { throw new Error("called"); },
    },
  });
  state = await mismatch.load("exec-6");
  assert.strictEqual(state.viewState, "error");
  assert.strictEqual(state.error.key, "contract");

  // Cancellation only when explicitly supported + execute scope;
  // after acceptance the backend state is reread.
  let cancelled = false;
  const cancellable = execution.createExecutionController({
    apiClient: {
      getExecution: async (id) => model(
        id, cancelled ? "cancelled" : "running"),
      getCognitiveState: async (id) => ({
        executionId: id,
        executionStatus: cancelled ? "cancelled" : "running",
        stages: stages(["running"]),
      }),
      cancelExecution: async () => { cancelled = true; },
    },
    auth: { hasScope: () => true },
    setTimeout: () => 1,
    clearTimeout: () => {},
  });
  state = await cancellable.load("exec-7");
  assert.strictEqual(state.canCancel, true);
  state = await cancellable.cancel();
  assert.strictEqual(cancelled, true);
  assert.strictEqual(state.execution.status, "cancelled");
  assert.strictEqual(state.canCancel, false);

  const unsupported = execution.createExecutionController({
    apiClient: {
      getExecution: async (id) => model(id, "running"),
      getCognitiveState: async (id) => ({
        executionId: id, executionStatus: "running",
        stages: stages(["running"]),
      }),
    },
    setTimeout: () => 1,
    clearTimeout: () => {},
  });
  state = await unsupported.load("exec-8");
  assert.strictEqual(state.cancelSupported, false);
  assert.strictEqual(state.canCancel, false);
  unsupported.dispose();

  console.log("node-ok");
})().catch((error) => { console.error(error); process.exit(1); });
"""


class ExecutionDashboardTests(unittest.TestCase):
    def test_frontend_layer_under_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "run.js"
            script.write_text(NODE_SCRIPT, encoding="utf-8")
            result = subprocess.run(
                [node, str(script),
                 str(ROOT / "frontend/execution.js")],
                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("node-ok", result.stdout)

    def test_page_wiring_and_accessibility(self):
        self.assertIn("renderExecutionPage", APP_JS)
        self.assertIn("renderExecutionDashboard", APP_JS)
        self.assertIn("createExecutionDashboardController", APP_JS)
        self.assertIn("executionDashboard.stop()", APP_JS)
        self.assertIn("Dashboard da execução", APP_JS)
        self.assertIn("Pipeline cognitivo", APP_JS)
        self.assertIn("Resposta", APP_JS)
        self.assertIn("Metadados e horários", APP_JS)
        self.assertIn('document.createElement("progress")', APP_JS)
        self.assertIn("aria-valuetext", APP_JS)
        self.assertIn('role", "status"', APP_JS)
        self.assertIn('role", "alert"', APP_JS)
        self.assertIn('document.createElement("time")', APP_JS)
        for route in ("trace", "memory", "knowledge",
                      "learning", "evolution"):
            self.assertIn(f'"{route}"', APP_JS)
        self.assertIn('href="execution.css"', INDEX)
        self.assertLess(INDEX.index('src="execution.js"'),
                        INDEX.index('src="app.js"'))
        self.assertIn("@media (max-width: 768px)", EXECUTION_CSS)
        self.assertIn("@media (max-width: 480px)", EXECUTION_CSS)
        self.assertIn("var(--color-", EXECUTION_CSS)
        self.assertIn("prefers-reduced-motion", EXECUTION_CSS)

    def test_no_secrets_storage_innerhtml_or_direct_fetch(self):
        for source in (EXECUTION_JS, APP_JS):
            self.assertNotIn("localStorage", source)
            self.assertNotIn("sessionStorage", source)
            self.assertNotIn("innerHTML", source)
        self.assertNotIn("fetch(", EXECUTION_JS)
        config = json.loads(
            (ROOT / "frontend/config.example.json").read_text(
                encoding="utf-8"))
        self.assertEqual(config["executionPollIntervalMs"], 3000)
        self.assertEqual(config["executionPollMaxAttempts"], 40)
        for key in config:
            self.assertNotRegex(
                key, r"(?i)(secret|password|token|api[_-]?key)")

    def test_gate_insufficient_then_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonlStore(str(Path(tmp) / "ui_execution.jsonl"))
            platform = UiExecutionPlatform(
                UiExecutionConfig(), store=store)
            gate = platform.gate()
            self.assertFalse(gate["ready"])
            self.assertEqual(gate["status"], "insufficient data")

            now = datetime.now(timezone.utc).isoformat()
            gate = platform.declare({
                "declared_by": "dev",
                "approved_by": "reviewer",
                "declared_at": now,
                "validated_issue_103": True,
                "validated_issue_104": True,
                "validated_issue_105": True,
                "validated_v1_29_contract": True,
                "validated_v1_30_security": True,
                "topics": {
                    topic: "docs/ui/execution-dashboard.md"
                    for topic in ALL_TOPICS
                },
            })
            self.assertTrue(gate["ready"], gate)
            self.assertEqual(gate["covered"], len(ALL_TOPICS))

    def test_gate_rejects_secrets_and_self_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonlStore(str(Path(tmp) / "ui_execution.jsonl"))
            platform = UiExecutionPlatform(
                UiExecutionConfig(), store=store)
            with self.assertRaises(ValueError):
                platform.declare({"api_key": "fake"})
            gate = platform.declare({
                "declared_by": "same",
                "approved_by": "same",
                "declared_at": datetime.now(
                    timezone.utc).isoformat(),
                "topics": {},
            })
            self.assertFalse(gate["ready"])
            self.assertIn("independent approval required",
                          gate["blockers"])


if __name__ == "__main__":
    unittest.main()
