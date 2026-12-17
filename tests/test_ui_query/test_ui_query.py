"""Tests for the Query Interface (issue #105).

Unit/component/integration/validation/error-state/loading-state/
accessibility/regression checks run the shipped frontend query
layer under Node with a fake API client (no network, no secret).
Gate tests cover the declared-evidence platform.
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

from src.ui_query.catalog import ALL_TOPICS  # noqa: E402
from src.ui_query.config import UiQueryConfig  # noqa: E402
from src.ui_query.platform import UiQueryPlatform  # noqa: E402
from src.ui_query.store import JsonlStore  # noqa: E402

QUERY_JS = (ROOT / "frontend/query.js").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
QUERY_CSS = (ROOT / "frontend/query.css").read_text(encoding="utf-8")

NODE_SCRIPT = r"""
const assert = require("assert");
const query = require(process.argv[2]);

(async () => {
  // Config: defaults, bounds, secrets rejected hard.
  assert.strictEqual(query.validateConfig({}).maxLength, 4000);
  assert.strictEqual(
    query.validateConfig({ queryMaxLength: 500 }).maxLength, 500);
  assert.strictEqual(
    query.validateConfig({ queryMaxLength: 10 }).maxLength, 4000);
  assert.throws(() => query.validateConfig({ apiKey: "fake" }));
  assert.throws(() => query.validateConfig({ token: "fake" }));

  // Validation: empty, whitespace, oversized, control chars, valid.
  assert.strictEqual(query.validateQuery("").valid, false);
  assert.strictEqual(query.validateQuery("   ").valid, false);
  assert.strictEqual(query.validateQuery(null).valid, false);
  const small = query.validateConfig({ queryMaxLength: 100 });
  const over = query.validateQuery("x".repeat(101), small);
  assert.strictEqual(over.valid, false);
  assert.ok(over.error.includes("100"));
  assert.strictEqual(
    query.validateQuery("ok\u0007bad").valid, false);
  const ok = query.validateQuery("  vendas por mês?  ");
  assert.strictEqual(ok.valid, true);
  assert.strictEqual(ok.value, "vendas por mês?");

  // Error mapping: distinct, sanitized, no internal detail leaks.
  const cases = [
    [{ status: 400, message: "stack secret detail" }, "validation"],
    [{ status: 422 }, "validation"],
    [{ status: 401 }, "authentication"],
    [{ status: 403 }, "authorization"],
    [{ status: 500 }, "server"],
    [{ status: 503 }, "unavailable"],
    [{ status: 504 }, "timeout"],
    [{ kind: "timeout" }, "timeout"],
    [{ kind: "cancelled" }, "cancelled"],
    [{ kind: "network" }, "network"],
    [{ kind: "contract" }, "contract"],
    [{}, "unexpected"],
  ];
  for (const [error, key] of cases) {
    const mapped = query.mapError(error);
    assert.strictEqual(mapped.key, key);
    assert.ok(!mapped.message.includes("secret"));
    assert.ok(!mapped.message.includes("stack"));
  }
  assert.strictEqual(
    query.mapError({ status: 500, correlationId: "corr-1" })
      .correlationId, "corr-1");
  assert.strictEqual(
    query.mapError({ status: 500, correlationId: "<script>" })
      .correlationId, null);

  // Pipeline: textual state from declared execution status only.
  let stages = query.pipelineState("running");
  assert.strictEqual(stages[0].state, "done");
  assert.strictEqual(stages[1].state, "active");
  assert.strictEqual(stages[2].state, "pending");
  assert.ok(query.pipelineState("completed")
    .every((s) => s.state === "done"));
  assert.ok(query.pipelineState(null)
    .every((s) => s.state === "pending"));

  // Happy path: submit via API client, execution_id captured,
  // recent history in memory, auth context updated.
  const calls = [];
  const contexts = [];
  const controller = query.createQueryController({
    apiClient: { ask: async (input) => {
      calls.push(input);
      return { executionId: "exec-1", status: "running",
               correlationId: "corr-9" };
    } },
    auth: { hasScope: () => true,
            setContext: (c) => contexts.push(c) },
  });
  assert.strictEqual(controller.getState().status, "initial");
  assert.strictEqual(controller.canSubmit(), false);
  controller.setQuery("vendas por mês?");
  assert.strictEqual(controller.getState().status, "ready");
  assert.strictEqual(controller.canSubmit(), true);
  let state = await controller.submit();
  assert.strictEqual(state.status, "success");
  assert.strictEqual(state.executionId, "exec-1");
  assert.strictEqual(state.executionStatus, "running");
  assert.deepStrictEqual(calls, [{ query: "vendas por mês?" }]);
  assert.deepStrictEqual(contexts,
    [{ correlationId: "corr-9", executionId: "exec-1" }]);
  assert.strictEqual(state.recent.length, 1);
  assert.strictEqual(state.recent[0].executionId, "exec-1");
  controller.clearRecent();
  assert.strictEqual(controller.getState().recent.length, 0);

  // Invalid submit never reaches the API client.
  const guarded = query.createQueryController({
    apiClient: { ask: async () => { throw new Error("called"); } },
  });
  guarded.setQuery("   ");
  state = await guarded.submit();
  assert.strictEqual(state.status, "empty");
  assert.ok(state.validationError);

  // No execute scope: disabled + 403 outcome, API never called.
  const forbidden = query.createQueryController({
    apiClient: { ask: async () => { throw new Error("called"); } },
    auth: { hasScope: () => false },
  });
  forbidden.setQuery("pergunta válida");
  assert.strictEqual(forbidden.canSubmit(), false);
  state = await forbidden.submit();
  assert.strictEqual(state.status, "error");
  assert.strictEqual(state.error.key, "authorization");

  // No API client: honest unavailable, no invented route.
  const offline = query.createQueryController({});
  offline.setQuery("pergunta válida");
  state = await offline.submit();
  assert.strictEqual(state.error.key, "unavailable");

  // Loading/processing + duplicate submit blocked + cancellation.
  let resolveAsk;
  const slow = query.createQueryController({
    apiClient: { ask: () => new Promise((r) => { resolveAsk = r; }) },
  });
  slow.setQuery("consulta lenta");
  const pending = slow.submit();
  await Promise.resolve();
  assert.strictEqual(slow.getState().busy, true);
  assert.strictEqual(slow.canSubmit(), false);
  const duplicate = await slow.submit();
  assert.strictEqual(duplicate.busy, true);
  state = slow.cancel();
  assert.strictEqual(state.status, "cancelled");
  resolveAsk({ executionId: "exec-late", status: "running" });
  await pending;
  assert.strictEqual(slow.getState().status, "cancelled");
  assert.strictEqual(slow.getState().executionId, null);

  // API errors land in error/timeout states with safe messages.
  for (const [error, status, key] of [
    [{ status: 400 }, "error", "validation"],
    [{ status: 401 }, "error", "authentication"],
    [{ status: 403 }, "error", "authorization"],
    [{ status: 422 }, "error", "validation"],
    [{ status: 500 }, "error", "server"],
    [{ status: 503 }, "error", "unavailable"],
    [{ kind: "timeout" }, "timeout", "timeout"],
  ]) {
    const failing = query.createQueryController({
      apiClient: { ask: async () => { throw error; } },
    });
    failing.setQuery("pergunta válida");
    state = await failing.submit();
    assert.strictEqual(state.status, status);
    assert.strictEqual(state.error.key, key);
  }

  // Contract violation: missing execution_id is an error, not data.
  const broken = query.createQueryController({
    apiClient: { ask: async () => ({ status: "running" }) },
  });
  broken.setQuery("pergunta válida");
  state = await broken.submit();
  assert.strictEqual(state.status, "error");
  assert.strictEqual(state.error.key, "contract");

  console.log("node-ok");
})().catch((error) => { console.error(error); process.exit(1); });
"""


class QueryInterfaceTests(unittest.TestCase):
    def test_frontend_layer_under_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "run.js"
            script.write_text(NODE_SCRIPT, encoding="utf-8")
            result = subprocess.run(
                [node, str(script), str(ROOT / "frontend/query.js")],
                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("node-ok", result.stdout)

    def test_page_wiring_and_accessibility(self):
        # Query page in the shell, wired only through the API client.
        self.assertIn("renderQueryPage", APP_JS)
        self.assertIn("createQueryController", APP_JS)
        self.assertIn("#/execution/", APP_JS)
        self.assertIn("state.executionId", APP_JS)
        # Accessible form: label, describedby, live feedback, alert.
        self.assertIn('label.htmlFor = "query-input"', APP_JS)
        self.assertIn("aria-describedby", APP_JS)
        self.assertIn('aria-live", "polite"', APP_JS)
        self.assertIn('role", "alert"', APP_JS)
        # Keyboard submit: Enter sends, Shift+Enter breaks line.
        self.assertIn('event.key === "Enter" && !event.shiftKey', APP_JS)
        # Examples + recent history rendered.
        self.assertIn("QUERY_EXAMPLES", APP_JS)
        self.assertIn("renderRecentQueries", APP_JS)
        # Assets loaded before the shell script.
        self.assertIn('href="query.css"', INDEX)
        self.assertLess(INDEX.index('src="query.js"'),
                        INDEX.index('src="app.js"'))
        # Responsive query styles on design tokens.
        self.assertIn("@media (max-width: 768px)", QUERY_CSS)
        self.assertIn("@media (max-width: 480px)", QUERY_CSS)
        self.assertIn("var(--color-", QUERY_CSS)

    def test_no_secrets_or_storage_or_innerhtml(self):
        for source in (QUERY_JS, APP_JS):
            self.assertNotIn("localStorage", source)
            self.assertNotIn("sessionStorage", source)
            self.assertNotIn("innerHTML", source)
        config = json.loads(
            (ROOT / "frontend/config.example.json").read_text(
                encoding="utf-8"))
        self.assertEqual(config["queryMaxLength"], 4000)
        for key in config:
            self.assertNotRegex(
                key, r"(?i)(secret|password|token|api[_-]?key)")

    def test_gate_insufficient_then_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonlStore(str(Path(tmp) / "ui_query.jsonl"))
            platform = UiQueryPlatform(UiQueryConfig(), store=store)
            gate = platform.gate()
            self.assertFalse(gate["ready"])
            self.assertEqual(gate["status"], "insufficient data")
            now = datetime.now(timezone.utc).isoformat()
            gate = platform.declare({
                "declared_by": "dev",
                "approved_by": "reviewer",
                "declared_at": now,
                "validated_issue_102": True,
                "validated_issue_103": True,
                "validated_issue_104": True,
                "validated_v1_29_contract": True,
                "validated_v1_30_security": True,
                "topics": {topic: "docs/ui/query-interface.md"
                           for topic in ALL_TOPICS},
            })
            self.assertTrue(gate["ready"], gate)
            self.assertEqual(gate["covered"], len(ALL_TOPICS))
            self.assertEqual(gate["cost"], 0.0)

    def test_gate_rejects_secrets_and_self_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonlStore(str(Path(tmp) / "ui_query.jsonl"))
            platform = UiQueryPlatform(UiQueryConfig(), store=store)
            with self.assertRaises(ValueError):
                platform.declare({"api_key": "fake"})
            gate = platform.declare({
                "declared_by": "same",
                "approved_by": "same",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "topics": {},
            })
            self.assertFalse(gate["ready"])


if __name__ == "__main__":
    unittest.main()
