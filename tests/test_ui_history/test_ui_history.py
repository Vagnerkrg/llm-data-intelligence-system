"""Execution History tests (#110): JS layer under Node + gate."""
import json, subprocess, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
import sys; sys.path.insert(0, str(ROOT))
from src.ui_history.catalog import ALL_TOPICS
from src.ui_history.config import UiHistoryConfig
from src.ui_history.platform import UiHistoryPlatform, VALIDATIONS
from src.ui_history.store import JsonlStore

JS = r"""
const h = require(process.argv[1]);
const assert = require("assert");
(async () => {
  const calls = [];
  const page = { total: 25, metadata: {}, items: [
    { executionId: "exec-2", status: "succeeded",
      createdAt: "2026-12-06T01:00:00Z", durationMs: 4820,
      correlationId: "corr-2",
      metadata: { query_summary: "vendas por mês sk-1234567890abcdef" },
      result: { answer: "ok contato a@b.com" } },
    { executionId: "exec-1", status: "failed",
      createdAt: "2026-12-06T00:00:00Z", durationMs: null,
      metadata: {}, result: null },
    { status: "running" },
  ] };
  const api = { getExecutions: async (query) => {
    calls.push(query); return page; } };
  const c = h.createHistoryController({ apiClient: api, config: {} });
  let s = await c.load();
  assert.equal(s.viewState, "ready");
  assert.equal(s.items.length, 2);           // invalid dropped
  assert.equal(s.items[0].executionId, "exec-2");  // backend order kept
  assert.equal(s.model.totalPages, 3);
  assert.equal(s.model.hasNext, true);
  assert.ok(!JSON.stringify(s.items).includes("sk-1234"));
  assert.ok(!JSON.stringify(s.items).includes("a@b.com"));
  assert.equal(s.items[1].querySummary, null);  // never invented
  assert.equal(s.items[0].links.trace, "#/trace/exec-2");
  assert.equal(s.items[0].links.evolution, "#/evolution/exec-2");
  assert.deepEqual(calls[0], { page: 1, page_size: 10,
    sort: "created_at", order: "desc" });
  // Pagination / sorting / filtering go to the backend.
  await c.nextPage(); assert.equal(calls[1].page, 2);
  await c.previousPage(); assert.equal(calls[2].page, 1);
  await c.applyFilters({ status: "failed", executionId: "exec-1",
    sort: "duration_ms", order: "asc", pageSize: 5,
    query: "vendas", dateFrom: "2026-12-01" });
  assert.equal(calls[3].status, "failed");
  assert.equal(calls[3].execution_id, "exec-1");
  assert.equal(calls[3].sort, "duration_ms");
  assert.equal(calls[3].page_size, 5);
  assert.equal(calls[3].query, undefined);      // unsupported: not sent
  assert.equal(calls[3].date_from, undefined);  // unsupported: not sent
  // Declared support enables query/date filters.
  const c2 = h.createHistoryController({ apiClient: api, config: {
    historySupportsQuerySearch: true, historySupportsDateFilter: true } });
  await c2.applyFilters({ query: "vendas", dateFrom: "2026-12-01",
    dateTo: "2026-12-06" });
  assert.equal(calls[4].query, "vendas");
  assert.equal(calls[4].date_from, "2026-12-01");
  // Empty, unsupported contract, 401/403/404/429/500/timeout.
  const empty = h.createHistoryController({ config: {}, apiClient:
    { getExecutions: async () => ({ items: [], total: 0,
      metadata: {} }) } });
  assert.equal((await empty.load()).viewState, "empty");
  const unsupported = h.createHistoryController({ config: {},
    apiClient: { getExecutions: async () => { throw {
      kind: "contract", code: "EXECUTIONS_LIST_UNSUPPORTED" }; } } });
  s = await unsupported.load();
  assert.equal(s.viewState, "unavailable");
  assert.equal(s.error.key, "unsupported");
  for (const [status, key, view] of [
      [401, "authentication", "error"], [403, "authorization", "error"],
      [404, "not_found", "not_found"], [429, "rate_limit", "unavailable"],
      [500, "server", "error"]]) {
    const ctl = h.createHistoryController({ config: {}, apiClient:
      { getExecutions: async () => { throw { status }; } } });
    s = await ctl.load();
    assert.equal(s.error.key, key); assert.equal(s.viewState, view);
    assert.equal(s.model, null);
  }
  const slow = h.createHistoryController({ config: {}, apiClient:
    { getExecutions: async () => { throw { kind: "timeout" }; } } });
  assert.equal((await slow.load()).error.key, "timeout");
  const denied = h.createHistoryController({ config: {}, apiClient: api,
    auth: { hasScope: () => false } });
  s = await denied.load();
  assert.equal(s.error.key, "authorization"); assert.equal(s.items.length, 0);
  const down = h.createHistoryController({ config: {}, apiClient: {} });
  assert.equal((await down.load()).viewState, "unavailable");
  assert.equal(h.formatDuration(4820), "4,82 s");
  assert.equal(h.formatDuration(null), null);
  assert.throws(() => h.validateConfig({ token: "x" }));
  console.log("js-ok");
})();
"""

class TestHistory(unittest.TestCase):
    def test_js_layer(self):
        out = subprocess.run(["node", "-e", JS,
            str(ROOT / "frontend/history.js")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("js-ok", out.stdout)

    def test_shell_wiring_and_accessibility(self):
        app = (ROOT / "frontend/app.js").read_text()
        idx = (ROOT / "frontend/index.html").read_text()
        css = (ROOT / "frontend/history.css").read_text()
        for needle in ("renderHistoryPage", "createHistoryController",
                       "history-search-id", "history-status",
                       "Anterior", "Próxima", 'role", "alert"',
                       'role", "status"', "aria-label"):
            self.assertIn(needle, app)
        self.assertIn("history.js", idx)
        self.assertIn("history.css", idx)
        self.assertIn("prefers-reduced-motion", css)
        js = (ROOT / "frontend/history.js").read_text()
        for banned in ("innerHTML", "localStorage", "fetch("):
            self.assertNotIn(banned, js)
        cfg = json.loads((ROOT / "frontend/config.example.json").read_text())
        self.assertFalse(cfg["historySupportsDateFilter"])
        self.assertFalse(cfg["historySupportsQuerySearch"])

    def test_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = UiHistoryPlatform(
                UiHistoryConfig(store_path=f"{tmp}/s.jsonl"),
                store=JsonlStore(f"{tmp}/s.jsonl"))
            self.assertEqual(platform.gate()["status"], "insufficient data")
            payload = {"declared_by": "a", "approved_by": "b",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "topics": {t: "docs/ui/execution-history.md"
                           for t in ALL_TOPICS}}
            payload.update({v: True for v in VALIDATIONS})
            self.assertTrue(platform.declare(payload)["ready"])
            payload["approved_by"] = "a"
            self.assertFalse(platform.declare(payload)["ready"])

if __name__ == "__main__":
    unittest.main()
