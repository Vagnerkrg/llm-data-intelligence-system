"""UI Integration Test Suite (issue #112).

Cross-layer scenarios over the shipped frontend layers (#101-#111)
under Node with deterministic fixtures/mocks (fixtures.js): complete
execution flow, auth/authz flows, error/retry/timeout flows, state
transitions, id propagation, contract compatibility, sanitization and
regression checks. No network, no real credential, no backend-internal
access. Static checks cover shell wiring, accessibility markers and
responsive breakpoints; the gate tests cover declared evidence.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.ui_integration.catalog import ALL_TOPICS, FRONTEND_LAYERS  # noqa: E402
from src.ui_integration.config import UiIntegrationConfig  # noqa: E402
from src.ui_integration.platform import (  # noqa: E402
    VALIDATIONS, UiIntegrationPlatform)
from src.ui_integration.store import JsonlStore  # noqa: E402

NODE_SCRIPT = r"""
const assert = require("assert");
const path = require("path");
const root = process.argv[1];
const fx = require(path.join(root,
  "tests/test_ui_integration/fixtures.js"));
const apiClient = require(path.join(root, "frontend/api-client.js"));
const auth = require(path.join(root, "frontend/auth.js"));
const query = require(path.join(root, "frontend/query.js"));
const execution = require(path.join(root, "frontend/execution.js"));
const trace = require(path.join(root, "frontend/trace.js"));
const mk = require(path.join(root, "frontend/memory-knowledge.js"));
const le = require(path.join(root,
  "frontend/learning-evolution.js"));
const history = require(path.join(root, "frontend/history.js"));
const states = require(path.join(root, "frontend/states.js"));
const noSleep = () => Promise.resolve();
const noTimers = { setTimeout: () => 1, clearTimeout: () => {} };

(async () => {
  /* --- Authentication + authorization flow (#104) --- */
  const anon = auth.createAuthManager({});
  await anon.restore();
  assert.strictEqual(anon.guardRoute("query").redirect, "login");
  assert.strictEqual(anon.guardRoute("system-status").allowed, true);

  const manager = auth.createAuthManager({
    provider: fx.createAuthProvider(["read", "execute"]) });
  const session = await manager.restore();
  assert.strictEqual(session.status, "authenticated");
  assert.strictEqual(manager.guardRoute("query").allowed, true);
  assert.strictEqual(manager.guardRoute("history").allowed, true);
  assert.ok(manager.visibleRoutes().includes("query"));

  const reader = auth.createAuthManager({
    provider: fx.createAuthProvider(["read"]) });
  await reader.restore();
  assert.strictEqual(reader.guardRoute("query").redirect, "forbidden");
  assert.strictEqual(reader.getState().authenticated, true);

  /* --- Complete execution flow: Query -> API Client -> POST /ask
         -> execution_id -> Dashboard -> Trace -> Memory/Knowledge
         -> Learning -> Evolution -> History --- */
  const transport = fx.createFakeTransport();
  const client = apiClient.createApiClient({
    transport, sleep: noSleep, authProvider: manager,
    config: { retry: { maxAttempts: 2, baseDelayMs: 0,
      maxDelayMs: 0 } } });

  const queryCtl = query.createQueryController(
    { apiClient: client, auth: manager });
  queryCtl.setQuery("vendas por mês?");
  let state = await queryCtl.submit();
  assert.strictEqual(state.status, "success");
  assert.strictEqual(state.executionId, fx.EXECUTION_ID);
  assert.strictEqual(state.correlationId, fx.CORRELATION_ID);
  assert.strictEqual(manager.getState().executionId, fx.EXECUTION_ID);
  assert.strictEqual(manager.getState().correlationId,
    fx.CORRELATION_ID);
  const ask = transport.requests[0];
  assert.strictEqual(ask.method, "POST");
  assert.ok(ask.url.endsWith("/ask"));
  assert.strictEqual(ask.body.query, "vendas por mês?");
  assert.ok(ask.headers["X-Correlation-ID"]);

  const dash = execution.createExecutionController(
    { apiClient: client, auth: manager, ...noTimers });
  state = await dash.load(fx.EXECUTION_ID);
  assert.strictEqual(state.viewState, "completed");
  assert.strictEqual(state.answer, "Resposta final");
  assert.strictEqual(state.progress.percent, 100);
  const hrefs = state.navigation.map((item) => item.href || item.route
    || JSON.stringify(item)).join(" ");
  for (const view of ["trace", "memory", "knowledge", "learning",
                      "evolution"]) {
    assert.ok(hrefs.includes(view), view);
    assert.ok(hrefs.includes(fx.EXECUTION_ID), view);
  }

  const traceCtl = trace.createTraceController(
    { apiClient: client, auth: manager, ...noTimers });
  state = await traceCtl.load(fx.EXECUTION_ID);
  assert.strictEqual(state.viewState, "ready");
  assert.strictEqual(state.correlationId, fx.CORRELATION_ID);
  const order = state.events.map((event) => event.stage);
  assert.deepStrictEqual(order, ["reasoning", "planning",
    "execution", "evaluation", "learning", "evolution"]);

  const mem = mk.createMemoryController(
    { apiClient: client, auth: manager, config: {} });
  state = await mem.load(fx.EXECUTION_ID);
  assert.strictEqual(state.viewState, "ready");
  assert.ok(!JSON.stringify(state).includes(fx.SENSITIVE));
  assert.ok(!JSON.stringify(state).includes("example.com"));

  const know = mk.createKnowledgeController(
    { apiClient: client, auth: manager, config: {} });
  state = await know.load(fx.EXECUTION_ID);
  assert.strictEqual(state.viewState, "ready");

  const learn = le.createLearningController(
    { apiClient: client, auth: manager, config: {} });
  state = await learn.load(fx.EXECUTION_ID);
  assert.strictEqual(state.viewState, "ready");
  assert.strictEqual(state.summary.counts.signal, 1);

  const evolve = le.createEvolutionController(
    { apiClient: client, auth: manager, config: {} });
  state = await evolve.load(fx.EXECUTION_ID);
  assert.strictEqual(state.viewState, "ready");

  /* History: honest unavailable without a declared list endpoint;
     ready only when the deployment declares the contract path. */
  const hist = history.createHistoryController(
    { apiClient: client, auth: manager, config: {} });
  state = await hist.load();
  assert.strictEqual(state.viewState, "unavailable");
  const listClient = apiClient.createApiClient({
    transport: fx.createFakeTransport(), sleep: noSleep,
    authProvider: manager,
    config: { executionsListPath: "/api/v1/executions" } });
  const hist2 = history.createHistoryController(
    { apiClient: listClient, auth: manager, config: {} });
  state = await hist2.load();
  assert.strictEqual(state.viewState, "ready");
  assert.strictEqual(state.items[0].executionId, fx.EXECUTION_ID);
  assert.strictEqual(state.items[0].links.trace,
    "#/trace/" + fx.EXECUTION_ID);

  /* Every read carried the execution id; nothing called internals. */
  for (const request of transport.requests.slice(1)) {
    assert.ok(request.url.includes(fx.EXECUTION_ID), request.url);
    assert.strictEqual(request.headers["X-Execution-ID"],
      fx.EXECUTION_ID);
  }

  /* --- Error flow: API error -> mapping -> UI state -> retry --- */
  for (const [status, category] of [[400, "validation"],
      [401, "authentication"], [403, "authorization"],
      [404, "not_found"], [422, "validation"],
      [429, "rate_limited"], [500, "server"], [503, "server"]]) {
    const descriptor = states.mapError({ status,
      message: "internal detail", correlationId: fx.CORRELATION_ID });
    assert.strictEqual(descriptor.category, category, status);
    assert.ok(!descriptor.message.includes("internal"), status);
  }
  assert.notStrictEqual(states.mapError({ status: 401 }).title,
    states.mapError({ status: 403 }).title);
  assert.strictEqual(states.mapError({ code: "TIMEOUT" }).state,
    "timeout");
  assert.strictEqual(states.mapError(
    new TypeError("fetch failed")).category, "network");

  /* 401 clears the session through the client; 403 keeps it. */
  const failing401 = apiClient.createApiClient({
    transport: fx.createFakeTransport(
      { failures: { "/executions/": 401 } }),
    sleep: noSleep, authProvider: manager,
    config: { retry: { maxAttempts: 1 } } });
  await assert.rejects(failing401.getExecution(fx.EXECUTION_ID),
    (error) => error.kind === "authentication"
      && error.correlationId === fx.CORRELATION_ID
      && !JSON.stringify(error).includes("internal detail"));
  assert.strictEqual(manager.getState().authenticated, false);

  const manager2 = auth.createAuthManager({
    provider: fx.createAuthProvider(["read"]) });
  await manager2.restore();
  const failing403 = apiClient.createApiClient({
    transport: fx.createFakeTransport(
      { failures: { "/executions/": 403 } }),
    sleep: noSleep, authProvider: manager2,
    config: { retry: { maxAttempts: 1 } } });
  await assert.rejects(failing403.getExecution(fx.EXECUTION_ID),
    (error) => error.kind === "authorization");
  assert.strictEqual(manager2.getState().authenticated, true);

  /* Network failure + bounded retry on idempotent GET; ask never
     retries (no duplicated execution). */
  let attempts = 0;
  const flaky = apiClient.createApiClient({
    sleep: noSleep,
    config: { retry: { maxAttempts: 3, baseDelayMs: 0,
      maxDelayMs: 0 } },
    transport: async (request) => {
      attempts += 1;
      if (attempts < 3) {
        return fx.response(503, fx.errorBody(503));
      }
      return fx.response(200, fx.executionPayload());
    } });
  assert.strictEqual(
    (await flaky.getExecution(fx.EXECUTION_ID)).status, "completed");
  assert.strictEqual(attempts, 3);
  attempts = 0;
  const askFlaky = apiClient.createApiClient({
    sleep: noSleep,
    config: { retry: { maxAttempts: 3, baseDelayMs: 0,
      maxDelayMs: 0 } },
    transport: async () => {
      attempts += 1;
      return fx.response(503, fx.errorBody(503));
    } });
  await assert.rejects(askFlaky.ask("pergunta?"));
  assert.strictEqual(attempts, 1);

  /* Region states: empty != error != unavailable; partial keeps
     data; retry budget is bounded. */
  let region = states.createRegion(
    { retry: { maxAttempts: 2, baseDelayMs: 10 } });
  region.startLoading();
  assert.strictEqual(region.succeed(false).state, "empty");
  region.startLoading();
  region.succeed(true);
  region.startLoading();
  assert.strictEqual(region.fail({ status: 503 }).state, "partial");
  region = states.createRegion();
  region.startLoading();
  assert.strictEqual(region.markUnavailable().state, "unavailable");
  assert.ok(states.canTransition("error", "retry"));
  assert.ok(!states.canTransition("success", "retry"));

  /* Contract compatibility: off-contract payload is a contract
     error, never guessed data; secret in payload is rejected. */
  const offContract = apiClient.createApiClient({
    sleep: noSleep,
    transport: async () => fx.response(200, { nope: true }) });
  await assert.rejects(offContract.getExecution(fx.EXECUTION_ID),
    (error) => error.kind === "contract");
  await assert.rejects(client.ask({ query: "q",
    context: { token: "fake" } }),
    (error) => error.code === "SECRET_IN_FRONTEND_PAYLOAD");

  /* Lifecycle regression: terminal status stops polling; unknown
     status never polls. */
  const unknown = execution.createExecutionController({
    apiClient: { getExecution: async (id) => ({
        executionId: id, status: "mystery", metadata: {},
        result: null, error: null }),
      getCognitiveState: async (id) => ({
        executionId: id, executionStatus: "mystery", stages: {} }) },
    auth: manager2, ...noTimers });
  state = await unknown.load(fx.EXECUTION_ID);
  assert.strictEqual(state.polling.active, false);

  console.log("node-ok");
})().catch((error) => { console.error(error); process.exit(1); });
"""


class UiIntegrationJsTest(unittest.TestCase):
    def test_cross_layer_flows_under_node(self):
        result = subprocess.run(
            ["node", "-e", NODE_SCRIPT, str(ROOT)],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0,
                         result.stderr + result.stdout)
        self.assertIn("node-ok", result.stdout)

    def test_shell_wiring_accessibility_responsive_statics(self):
        index = (ROOT / "frontend" / "index.html").read_text()
        app = (ROOT / "frontend" / "app.js").read_text()
        css = (ROOT / "frontend" / "app.css").read_text()
        scripts = ["api-client.js", "auth.js", "query.js",
                   "execution.js", "trace.js", "memory-knowledge.js",
                   "learning-evolution.js", "history.js",
                   "states.js", "app.js"]
        positions = [index.index(f'src="{name}"') for name in scripts]
        self.assertEqual(positions, sorted(positions))
        for marker in ("skip", "aria-current", "aria-live", "<main",
                       "<nav", "noscript"):
            self.assertIn(marker, index + app)
        for breakpoint in ("480px", "768px", "1024px"):
            self.assertIn(breakpoint, css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn(":focus-visible", css)
        # Presentation layer only: views never fetch or persist.
        for layer in FRONTEND_LAYERS:
            text = (ROOT / layer).read_text()
            self.assertNotIn("innerHTML", text, layer)
            self.assertNotIn("localStorage", text, layer)
            self.assertNotIn("sessionStorage", text, layer)
            if "api-client" not in layer and "app.js" not in layer:
                self.assertNotIn("fetch(", text, layer)
        # The shell fetches only its externalized public config.
        app_text = (ROOT / "frontend" / "app.js").read_text()
        self.assertEqual(app_text.count("fetch("), 1)
        self.assertIn('fetch("config.json"', app_text)


class UiIntegrationGateTest(unittest.TestCase):
    def _platform(self, tmp):
        path = str(Path(tmp) / "s.jsonl")
        return UiIntegrationPlatform(
            UiIntegrationConfig(store_path=path),
            store=JsonlStore(path))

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
                "topics": {t: "docs/ui/integration-testing.md"
                           for t in ALL_TOPICS},
            }
            payload.update({name: True for name in VALIDATIONS})
            gate = platform.declare(payload)
            self.assertTrue(gate["ready"], gate)
            self.assertEqual(gate["required"], len(ALL_TOPICS))
            self.assertEqual(len(VALIDATIONS), 13)
            with self.assertRaises(ValueError):
                platform.declare({"api_key": "nope"})


if __name__ == "__main__":
    unittest.main()
