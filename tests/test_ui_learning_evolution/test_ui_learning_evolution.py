"""Learning & Evolution Views tests (#109): JS layer under Node + gate."""
import json, subprocess, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
import sys; sys.path.insert(0, str(ROOT))
from src.ui_learning_evolution.catalog import ALL_TOPICS
from src.ui_learning_evolution.config import UiLearningEvolutionConfig
from src.ui_learning_evolution.platform import UiLearningEvolutionPlatform, VALIDATIONS
from src.ui_learning_evolution.store import JsonlStore

JS = r"""
const le = require(process.argv[1]);
const assert = require("assert");
(async () => {
  const learning = { executionId: "exec-1",
    signals: [{ id: "s1", signalType: "positive", confidence: 0.9,
      provenance: { source: "cognitive evaluation" },
      timestamp: "2026-12-06T00:00:00Z",
      metadata: { evaluation_id: "eval-1", api_key: "x" } }],
    outcomes: [{ id: "o1", outcomeType: "knowledge", success: true,
      confidence: 0.8, provenance: {}, metadata: {} }],
    metadata: { knowledge_updates: [{ id: "k1", status: "applied" }] } };
  const evolution = { executionId: "exec-1",
    decisions: [{ id: "d1", decisionType: "adapt", trigger: "drift",
      confidence: 0.7, provenance: {},
      metadata: { risk_level: "medium" } }],
    adaptations: [{ id: "a1", applied: true, adaptationType: "prompt",
      result: { summary: "ok" }, provenance: {},
      metadata: { before_summary: "old", after_summary: "new" } }],
    metadata: {} };
  const api = { getLearning: async () => learning,
                getEvolution: async () => evolution };
  const lc = le.createLearningController({ apiClient: api, config: {} });
  let s = await lc.load("exec-1");
  assert.equal(s.viewState, "ready");
  assert.equal(s.summary.counts.signal, 1);
  assert.equal(s.summary.counts.knowledge_update, 1);
  assert.equal(s.events[0].evaluationRef, "eval-1");
  assert.ok(!JSON.stringify(s.events).includes("api_key"));
  lc.toggleEvent("o1"); assert.equal(lc.getState().selectedKey, "o1");
  const ec = le.createEvolutionController({ apiClient: api, config: {} });
  s = await ec.load("exec-1");
  assert.equal(s.events[0].riskLevel, "medium");
  assert.equal(s.events[1].applied, true);
  assert.equal(s.events[1].beforeAfter.after, "new");
  // No declared risk/history -> null/absent, never invented.
  const bare = le.normalizeModel({ executionId: "e", decisions: [{}],
    adaptations: [], metadata: {} }, "e", "evolution",
    le.validateConfig({}));
  assert.equal(bare.events[0].riskLevel, null);
  assert.equal(bare.events.length, 1);
  // Empty, forbidden (no read scope), unavailable, contract mismatch.
  const empty = le.createLearningController({ config: {}, apiClient:
    { getLearning: async () => ({ executionId: "e", signals: [],
      outcomes: [], metadata: {} }) } });
  assert.equal((await empty.load("e")).viewState, "empty");
  const denied = le.createLearningController({ config: {}, apiClient: api,
    auth: { hasScope: () => false } });
  s = await denied.load("exec-1");
  assert.equal(s.viewState, "error"); assert.equal(s.model, null);
  const down = le.createEvolutionController({ config: {}, apiClient: {} });
  assert.equal((await down.load("exec-1")).viewState, "unavailable");
  const bad = le.createLearningController({ config: {}, apiClient:
    { getLearning: async () => ({ executionId: "other" }) } });
  s = await bad.load("exec-1");
  assert.equal(s.error.key, "contract");
  assert.throws(() => le.validateConfig({ token: "x" }));
  console.log("js-ok");
})();
"""

class TestLearningEvolution(unittest.TestCase):
    def test_js_layer(self):
        out = subprocess.run(["node", "-e", JS,
            str(ROOT / "frontend/learning-evolution.js")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("js-ok", out.stdout)

    def test_shell_wiring_and_accessibility(self):
        app = (ROOT / "frontend/app.js").read_text()
        idx = (ROOT / "frontend/index.html").read_text()
        css = (ROOT / "frontend/learning-evolution.css").read_text()
        for needle in ("renderCognitivePage", "createCognitiveController",
                       "aria-expanded", "aria-current", 'role", "alert"',
                       'role", "status"'):
            self.assertIn(needle, app)
        self.assertIn("learning-evolution.js", idx)
        self.assertIn("learning-evolution.css", idx)
        self.assertIn("prefers-reduced-motion", css)
        js = (ROOT / "frontend/learning-evolution.js").read_text()
        for banned in ("innerHTML", "localStorage", "fetch("):
            self.assertNotIn(banned, js)

    def test_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = UiLearningEvolutionPlatform(
                UiLearningEvolutionConfig(store_path=f"{tmp}/s.jsonl"),
                store=JsonlStore(f"{tmp}/s.jsonl"))
            self.assertEqual(platform.gate()["status"], "insufficient data")
            payload = {"declared_by": "a", "approved_by": "b",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "topics": {t: "docs/ui/learning-evolution.md"
                           for t in ALL_TOPICS}}
            payload.update({v: True for v in VALIDATIONS})
            self.assertTrue(platform.declare(payload)["ready"])
            payload["approved_by"] = "a"
            self.assertFalse(platform.declare(payload)["ready"])

if __name__ == "__main__":
    unittest.main()
