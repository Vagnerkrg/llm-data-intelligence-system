"""Issue #117: end-to-end flow layer (Node) + declared gate."""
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

from src.ui_e2e_flow.catalog import ALL_TOPICS  # noqa: E402
from src.ui_e2e_flow.config import UiE2eFlowConfig  # noqa: E402
from src.ui_e2e_flow.platform import UiE2eFlowPlatform  # noqa: E402
from src.ui_e2e_flow.store import JsonlStore  # noqa: E402

NODE_SCRIPT = r"""
const flow = require(process.argv[1]);
const assert = require("assert");
// happy path: query -> cognitive -> exploration views, id preserved
const c = flow.createFlowController({ maxRetryAttempts: 2 });
assert.strictEqual(
  c.startExecution({ executionId: "exec-1", correlationId: "corr-1",
    query: "receita por região?" }), "#/cognitive/exec-1");
for (const v of ["execution","trace","memory","knowledge","learning",
                 "evolution"]) {
  assert.strictEqual(c.contextFor(v).route, "#/" + v + "/exec-1");
  assert.strictEqual(c.contextFor(v).correlationId, "corr-1");
}
assert.strictEqual(c.links().history, "#/history");
assert.strictEqual(c.links()["system-status"], "#/system-status");
// refresh / direct route / back-forward recovery from hash alone
const c2 = flow.createFlowController({});
let s = c2.recoverFromHash("#/trace/exec-9");
assert.strictEqual(s.view, "trace");
assert.strictEqual(s.executionId, "exec-9");
s = c2.recoverFromHash("#/memory/exec-9");
assert.deepStrictEqual(s.history, ["#/trace/exec-9", "#/memory/exec-9"]);
assert.strictEqual(flow.parseRoute("#/nope").view, "not-found");
// lifecycle + polling termination
assert.strictEqual(flow.lifecycleState("succeeded"), "completed");
assert.strictEqual(flow.lifecycleState("running"), "running");
assert.strictEqual(flow.lifecycleState("failed"), "failed");
assert.strictEqual(flow.lifecycleState("timeout"), "timeout");
assert.strictEqual(flow.lifecycleState("weird"), "unknown");
assert.strictEqual(flow.shouldPoll("running", 0, 40), true);
assert.strictEqual(flow.shouldPoll("completed", 0, 40), false);
assert.strictEqual(flow.shouldPoll("running", 40, 40), false);
// final answer propagation, secret-like answer dropped
s = c.noteLifecycle("succeeded", "Resposta final.");
assert.strictEqual(s.finalAnswer, "Resposta final.");
s = c.noteLifecycle("succeeded", "api_key=abc123");
assert.strictEqual(s.finalAnswer, "Resposta final.");
// auth interruption resumes; authorization does not
c.noteInterruption("authentication", "trace", "exec-1");
assert.strictEqual(c.resumeAfterLogin(), "#/trace/exec-1");
c.noteInterruption("authorization", "trace", "exec-1");
assert.strictEqual(c.getState().returnTo, null);
// recovery: 401 != 403, bounded retry, no retry on validation/404
assert.strictEqual(c.recovery({ status: 401 }).action, "login");
assert.strictEqual(c.recovery({ status: 403 }).action, "forbidden");
assert.strictEqual(c.recovery({ status: 404 }).action, "unavailable");
assert.strictEqual(c.recovery({ status: 422 }).retryable, false);
assert.strictEqual(c.recovery({ kind: "timeout" }).action, "retry");
assert.strictEqual(c.recovery({ status: 503 }).action, "retry");
assert.strictEqual(c.recovery({ status: 503 }).action, "reload");
// sensitive query summary never kept
const c3 = flow.createFlowController({});
c3.startExecution({ executionId: "e", query: "mail me at a@b.com" });
assert.strictEqual(c3.getState().querySummary, null);
console.log("ok");
"""


class FlowLayerTest(unittest.TestCase):
    def test_flow_layer_under_node(self):
        result = subprocess.run(
            ["node", "-e", NODE_SCRIPT,
             str(ROOT / "frontend" / "e2e-flow.js")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ok", result.stdout)

    def test_shell_wiring_and_no_storage_or_fetch(self):
        index = (ROOT / "frontend" / "index.html").read_text()
        app = (ROOT / "frontend" / "app.js").read_text()
        layer = (ROOT / "frontend" / "e2e-flow.js").read_text()
        self.assertIn("e2e-flow.js", index)
        self.assertLess(index.index('src="e2e-flow.js"'),
                        index.index('src="app.js"'))
        self.assertIn("LlmE2eFlow.createFlowController", app)
        self.assertIn("noteInterruption", app)
        for forbidden in ("localStorage", "sessionStorage",
                          "innerHTML", "fetch("):
            self.assertNotIn(forbidden, layer)
        config = json.loads(
            (ROOT / "frontend" / "config.example.json").read_text())
        self.assertIn("flowMaxRetryAttempts", config)


class GateTest(unittest.TestCase):
    def _platform(self):
        tmp = tempfile.mkdtemp()
        return UiE2eFlowPlatform(
            UiE2eFlowConfig(store_path=f"{tmp}/d.jsonl"),
            JsonlStore(f"{tmp}/d.jsonl"))

    def test_empty_is_insufficient_data(self):
        gate = self._platform().gate()
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")

    def test_full_declaration_ready_and_secret_rejected(self):
        platform = self._platform()
        payload = {
            "declared_by": "dev", "approved_by": "reviewer",
            "declared_at": datetime.now(timezone.utc).isoformat(),
            "related_issues": {f"issue_{n}": True for n in
                               (103, 104, 105, 106, 107, 108, 109,
                                110, 111, 114, 115, 116)},
            "compatibility": {v: True for v in
                              ("v1_27", "v1_28", "v1_29", "v1_30")},
            "topics": {t: "docs/ui/end-to-end-flow.md"
                       for t in ALL_TOPICS},
        }
        self.assertTrue(platform.declare(payload)["ready"])
        with self.assertRaises(ValueError):
            platform.declare({**payload, "api_key": "x"})


if __name__ == "__main__":
    unittest.main()
