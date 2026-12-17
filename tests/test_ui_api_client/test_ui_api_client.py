"""Tests for the UI API Client Layer (issue #103).

Unit/integration/contract/error/timeout/cancellation/regression checks
run the shipped frontend client under Node with a fake transport (no
network, no real credential). Gate tests cover the declared-evidence
platform.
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

from src.ui_api_client.catalog import ALL_TOPICS, METHODS  # noqa: E402
from src.ui_api_client.config import UiApiClientConfig  # noqa: E402
from src.ui_api_client.platform import UiApiClientPlatform  # noqa: E402
from src.ui_api_client.store import JsonlStore  # noqa: E402

CLIENT_JS = (ROOT / "frontend/api-client.js").read_text(encoding="utf-8")
CLIENT_DTS = (ROOT / "frontend/api-client.d.ts").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "frontend/index.html").read_text(encoding="utf-8")

NODE_SCRIPT = r"""
const assert = require("assert");
const api = require(process.argv[1]);

function execution(overrides) {
  return Object.assign({
    execution_id: "exec-1", status: "completed",
    created_at: "2026-12-06T00:00:00Z", started_at: null,
    finished_at: null, duration_ms: 12.5,
    correlation_id: "corr-1",
    metadata: { correlation_id: "corr-1", source: "ui", values: {} },
    result: { answer: "resposta", data: {}, metadata: {} },
    error: null,
  }, overrides || {});
}
function response(status, body, headers) {
  return { status, headers: headers || {}, body: JSON.stringify(body) };
}
function errorBody(code, category, details) {
  return { error: { code, category, message: "public", severity: "error",
    execution_id: "exec-1", correlation_id: "corr-err",
    details: details || {} } };
}
const noSleep = () => Promise.resolve();

async function expectKind(promise, kind, code) {
  try {
    await promise;
  } catch (error) {
    assert.strictEqual(error.kind, kind, error && error.message);
    if (code) assert.strictEqual(error.code, code);
    return error;
  }
  assert.fail("expected rejection " + kind);
}

(async () => {
  // Configuration: externalized, validated, secret-free.
  assert.strictEqual(api.validateConfig({}).baseUrl, "/api/v1");
  assert.strictEqual(api.validateConfig({}).healthUrl, "/health");
  assert.strictEqual(
    api.validateConfig({ baseUrl: "https://example.com/api/v1" }).healthUrl,
    "https://example.com/health");
  assert.throws(() => api.validateConfig({ apiKey: "fake" }));
  assert.throws(() => api.validateConfig({ baseUrl: "http://example.com" }));
  assert.throws(() => api.validateConfig(
    { baseUrl: "https://user@example.com/api/v1" }));
  assert.throws(() => api.validateConfig({ timeoutMs: 10 }));

  // ask(): request builder, auth injection, correlation propagation.
  const seen = [];
  const hooks = [];
  const client = api.createApiClient({
    config: { retry: { maxAttempts: 3, baseDelayMs: 0, maxDelayMs: 0 } },
    sleep: noSleep,
    authProvider: {
      getAuthHeaders: () => ({ "X-API-Key": "fake-test-value",
                               "X-Other": "dropped" }),
      getAuthState: () => ({ authenticated: true, scopes: ["execute"] }),
    },
    hooks: {
      onLoadingChange: (e) => hooks.push(["loading", e.pending]),
      onError: (e) => hooks.push(["error", e.kind]),
    },
    transport: async (request) => {
      seen.push(request);
      return response(200, execution(), {
        "x-correlation-id": "corr-1", "x-execution-id": "exec-1",
        "set-cookie": "must-not-be-exposed",
      });
    },
  });
  const asked = await client.ask("  pergunta?  ",
    { correlationId: "corr-1" });
  assert.strictEqual(asked.executionId, "exec-1");
  assert.strictEqual(asked.result.answer, "resposta");
  assert.strictEqual(asked.meta.attempts, 1);
  assert.strictEqual(asked.meta.headers["set-cookie"], undefined);
  assert.strictEqual(seen[0].method, "POST");
  assert.strictEqual(seen[0].url, "/api/v1/ask");
  assert.strictEqual(seen[0].headers["X-API-Key"], "fake-test-value");
  assert.strictEqual(seen[0].headers["X-Other"], undefined);
  assert.strictEqual(seen[0].headers["X-Correlation-ID"], "corr-1");
  assert.strictEqual(seen[0].body.query, "pergunta?");
  assert.strictEqual(
    seen[0].body.options.metadata.correlation_id, "corr-1");
  assert.deepStrictEqual(hooks, [["loading", 1], ["loading", 0]]);
  assert.strictEqual(client.getPendingCount(), 0);

  // Validation failures reject (never throw past .catch) and send nothing.
  await expectKind(client.ask("   "), "validation", "INVALID_QUERY");
  await expectKind(client.ask({ query: "q", context: { token: "fake" } }),
    "validation", "SECRET_IN_FRONTEND_PAYLOAD");
  await expectKind(client.getExecution("../etc"), "validation",
    "INVALID_EXECUTION_ID");
  assert.strictEqual(seen.length, 1);

  // Contract methods and domain models.
  const routes = [];
  const reader = api.createApiClient({
    sleep: noSleep,
    transport: async (request) => {
      routes.push(request.method + " " + request.url);
      assert.strictEqual(request.headers["X-Execution-ID"],
        request.url === "/health" ? undefined : "exec-1");
      if (request.url.endsWith("/trace")) return response(200, {
        execution_id: "exec-1", status: "completed", events: [{
          event_id: "ev-1", execution_id: "exec-1",
          event_type: "stage", timestamp: "2026-12-06T00:00:00Z",
          component: "runtime", stage: "reasoning",
          status: "completed", metadata: {} }],
        metrics: [], errors: [] });
      if (request.url.endsWith("/cognitive-state")) return response(200, {
        execution_id: "exec-1", execution_status: "running",
        reasoning: { status: "active" } });
      if (request.url.endsWith("/memory")) return response(200, {
        execution_id: "exec-1", total: 1, items: [{
          id: "m-1", content: "fato", relevance: 0.5,
          source: {}, metadata: {} }] });
      if (request.url.endsWith("/knowledge")) return response(200, {
        execution_id: "exec-1", total: 1, items: [{
          id: "k-1", source: "doc", relevance: 0.9, metadata: {} }] });
      if (request.url.endsWith("/learning")) return response(200, {
        execution_id: "exec-1", signals: [], outcomes: [] });
      if (request.url.endsWith("/evolution")) return response(200, {
        execution_id: "exec-1", decisions: [], adaptations: [] });
      if (request.url === "/health") return response(200, {
        status: "healthy", app: "llm", version: "1.29.0",
        environment: "development" });
      return response(200, execution());
    },
  });
  assert.strictEqual((await reader.getExecution("exec-1")).status,
    "completed");
  assert.strictEqual(
    (await reader.getExecutionTrace("exec-1")).events[0].eventId, "ev-1");
  const cognitive = await reader.getCognitiveState("exec-1");
  assert.strictEqual(cognitive.stages.reasoning.status, "active");
  assert.strictEqual(cognitive.stages.evolution.status, "not_started");
  assert.strictEqual((await reader.getMemory("exec-1")).items[0].id, "m-1");
  assert.strictEqual(
    (await reader.getKnowledge("exec-1")).items[0].source, "doc");
  assert.deepStrictEqual((await reader.getLearning("exec-1")).signals, []);
  assert.deepStrictEqual(
    (await reader.getEvolution("exec-1")).decisions, []);
  assert.strictEqual((await reader.getSystemStatus()).status, "healthy");
  assert.deepStrictEqual(routes, [
    "GET /api/v1/executions/exec-1",
    "GET /api/v1/executions/exec-1/trace",
    "GET /api/v1/executions/exec-1/cognitive-state",
    "GET /api/v1/executions/exec-1/memory",
    "GET /api/v1/executions/exec-1/knowledge",
    "GET /api/v1/executions/exec-1/learning",
    "GET /api/v1/executions/exec-1/evolution",
    "GET /health",
  ]);

  // Honest contract gap: no list endpoint in V1.29, no invented call.
  let listCalls = 0;
  const noList = api.createApiClient({
    transport: async () => { listCalls += 1; return response(200, {}); },
  });
  await expectKind(noList.getExecutions(), "contract",
    "EXECUTIONS_LIST_UNSUPPORTED");
  assert.strictEqual(listCalls, 0);
  const withList = api.createApiClient({
    config: { executionsListPath: "/api/v1/executions" },
    transport: async (request) => {
      assert.strictEqual(request.url, "/api/v1/executions?limit=5");
      return response(200, { items: [execution()], total: 1 });
    },
  });
  assert.strictEqual(
    (await withList.getExecutions({ limit: 5 })).total, 1);

  // Error mapping for every category; details sanitized.
  const cases = [
    [422, "VALIDATION_ERROR", "validation", "validation"],
    [401, "AUTHENTICATION_REQUIRED", "authentication", "authentication"],
    [403, "FORBIDDEN", "authorization", "authorization"],
    [404, "EXECUTION_NOT_FOUND", "not_found", "not_found"],
    [409, "RESOURCE_CONFLICT", "conflict", "conflict"],
    [429, "TOO_MANY_REQUESTS", "rate_limit", "rate_limit"],
    [504, "TIMEOUT", "timeout", "timeout"],
    [503, "SERVICE_UNAVAILABLE", "infrastructure", "infrastructure"],
    [500, "INTERNAL_ERROR", "internal", "unexpected"],
  ];
  for (const [status, code, category, kind] of cases) {
    const failing = api.createApiClient({
      config: { retry: { maxAttempts: 1 } }, sleep: noSleep,
      transport: async () => response(status, errorBody(code, category, {
        api_key: "fake-test-value",
        errors: [{ location: ["body", "query"], type: "missing",
                   message: "Field required", input: "dropped" }],
      })),
    });
    const error = await expectKind(failing.getExecution("exec-1"), kind, code);
    assert.strictEqual(error.status, status);
    assert.strictEqual(error.correlationId, "corr-err");
    assert.ok(!JSON.stringify(error).includes("fake-test-value"));
    if (kind === "validation") {
      assert.deepStrictEqual(error.details.errors[0].location,
        ["body", "query"]);
      assert.strictEqual(error.details.errors[0].input, undefined);
    }
  }

  // Retry: GET retries transient failures; ask() never retries.
  let getAttempts = 0;
  const retrying = api.createApiClient({
    config: { retry: { maxAttempts: 3, baseDelayMs: 0, maxDelayMs: 0 } },
    sleep: noSleep,
    transport: async () => {
      getAttempts += 1;
      return getAttempts < 3
        ? response(503, errorBody("SERVICE_UNAVAILABLE", "infrastructure"),
                   { "retry-after": "0" })
        : response(200, execution());
    },
  });
  assert.strictEqual((await retrying.getExecution("exec-1")).meta.attempts, 3);
  let postAttempts = 0;
  const noPostRetry = api.createApiClient({
    config: { retry: { maxAttempts: 3, baseDelayMs: 0, maxDelayMs: 0 } },
    sleep: noSleep,
    transport: async () => {
      postAttempts += 1;
      return response(503,
        errorBody("SERVICE_UNAVAILABLE", "infrastructure"));
    },
  });
  await expectKind(noPostRetry.ask("pergunta"), "infrastructure");
  assert.strictEqual(postAttempts, 1);

  // Network failure maps and retries only for GET.
  let networkAttempts = 0;
  const network = api.createApiClient({
    config: { retry: { maxAttempts: 2, baseDelayMs: 0, maxDelayMs: 0 } },
    sleep: noSleep,
    transport: async () => {
      networkAttempts += 1;
      throw new Error("socket detail must not leak");
    },
  });
  const networkError = await expectKind(
    network.getExecution("exec-1"), "network", "NETWORK_ERROR");
  assert.strictEqual(networkAttempts, 2);
  assert.ok(!networkError.message.includes("socket"));

  // Timeout and cancellation are distinct.
  const slow = api.createApiClient({
    config: { timeoutMs: 100, retry: { maxAttempts: 1 } },
    transport: () => new Promise(() => {}),
  });
  await expectKind(slow.getExecution("exec-1"), "timeout",
    "REQUEST_TIMEOUT");
  const controller = new AbortController();
  const cancellable = api.createApiClient({
    config: { timeoutMs: 5000, retry: { maxAttempts: 1 } },
    transport: () => new Promise(() => {}),
  });
  const pending = cancellable.getExecution("exec-1",
    { signal: controller.signal });
  controller.abort();
  await expectKind(pending, "cancelled", "REQUEST_CANCELLED");

  // Authorization state blocks before HTTP; 401 notifies provider.
  let blockedCalls = 0;
  const readOnly = api.createApiClient({
    authProvider: { getAuthState: () => ({ scopes: ["read"] }) },
    transport: async () => {
      blockedCalls += 1; return response(200, execution());
    },
  });
  await expectKind(readOnly.ask("pergunta"), "authorization", "FORBIDDEN");
  assert.strictEqual(blockedCalls, 0);
  let authNotified = 0;
  const unauthenticated = api.createApiClient({
    config: { retry: { maxAttempts: 1 } },
    authProvider: { onAuthenticationError: () => { authNotified += 1; } },
    transport: async () => response(401,
      errorBody("AUTHENTICATION_REQUIRED", "authentication")),
  });
  await expectKind(unauthenticated.getExecution("exec-1"),
    "authentication");
  assert.strictEqual(authNotified, 1);

  // Contract regressions: unknown status and malformed JSON.
  const badStatus = api.createApiClient({
    transport: async () => response(200,
      execution({ status: "invented" })),
  });
  await expectKind(badStatus.getExecution("exec-1"), "contract",
    "INVALID_API_RESPONSE");
  const badJson = api.createApiClient({
    transport: async () => ({ status: 200, headers: {}, body: "{nope" }),
  });
  await expectKind(badJson.getExecution("exec-1"), "contract",
    "INVALID_API_RESPONSE");

  console.log("ok");
})().catch((error) => { console.error(error); process.exit(1); });
"""


def make_platform(tmp: str) -> UiApiClientPlatform:
    return UiApiClientPlatform(
        UiApiClientConfig(store_path=str(Path(tmp) / "ui_api_client.jsonl")),
        store=JsonlStore(str(Path(tmp) / "ui_api_client.jsonl")))


def full_payload(**overrides):
    payload = {
        "declared_by": "dev-a",
        "approved_by": "dev-b",
        "declared_at": datetime.now(timezone.utc).isoformat(),
        "validated_issue_101": True,
        "validated_issue_102": True,
        "validated_v1_29_contract": True,
        "validated_v1_30_security": True,
        "topics": {topic: "docs/ui/api-client.md" for topic in ALL_TOPICS},
    }
    payload.update(overrides)
    return payload


class ClientStaticTests(unittest.TestCase):
    def test_methods_and_models_typed(self):
        for method in METHODS:
            self.assertIn(method, CLIENT_JS)
            self.assertIn(method, CLIENT_DTS)
        for model in ("ExecutionModel", "ExecutionTraceModel",
                      "CognitiveStateModel", "MemoryModel",
                      "KnowledgeModel", "LearningModel",
                      "EvolutionModel", "ApiErrorModel"):
            self.assertIn(model, CLIENT_DTS)

    def test_no_credential_storage_or_direct_component_http(self):
        for forbidden in ("localStorage", "sessionStorage",
                          "document.cookie"):
            self.assertNotIn(forbidden, CLIENT_JS + APP_JS)
        self.assertIn("state.apiClient", APP_JS)
        self.assertIn("createShellApiClient", APP_JS)
        # Shell bootstrap may fetch config.json only; API data goes
        # through the client.
        self.assertEqual(APP_JS.count("fetch("), 1)
        self.assertIn('fetch("config.json"', APP_JS)

    def test_shell_loads_client_before_app(self):
        self.assertLess(INDEX.index('src="api-client.js"'),
                        INDEX.index('src="app.js"'))

    def test_config_example_public_only(self):
        config = json.loads(
            (ROOT / "frontend/config.example.json").read_text())
        self.assertEqual(
            set(config),
            {"appName", "environment", "apiBaseUrl", "apiTimeoutMs",
             "apiRetryMaxAttempts", "authMode", "queryMaxLength",
                          "queryRecentLimit", "executionPollIntervalMs",
                          "executionPollMaxAttempts", "tracePollIntervalMs",
                          "tracePollMaxAttempts", "traceMaxEvents",
                          "retrievalMaxItems", "retrievalPageSize",
                          "learningEvolutionMaxEvents",
                          "learningEvolutionContentMaxLength",
                          "retrievalPreviewLength",
                          "retrievalContentMaxLength", "historyPageSize",
                          "historySummaryMaxLength",
                          "historySupportsDateFilter",
                          "historySupportsQuerySearch", "uiRetryMaxAttempts",
                          "uiRetryBaseDelayMs", "uiRetryMaxDelayMs",
                          "systemStatusAutoRefresh",
                          "systemStatusRefreshIntervalMs",
                          "systemStatusRefreshMaxAttempts",
                          "systemStatusDetailMaxLength",
                          "systemStatusMaxComponents",
                          "telemetryEnabled", "telemetrySampleRate",
                          "telemetryBatchSize", "telemetryMaxQueue",
                          "telemetrySlowRequestMs",
                          "telemetrySlowPageMs",
                          "cognitivePollIntervalMs",
                          "cognitivePollMaxAttempts",
                          "cognitiveAnswerMaxLength",
                          "cognitiveSummaryMaxLength",
                          "cognitiveMaxTransitions",
                          "cognitiveMaxMetrics", "flowMaxRetryAttempts",
                          "flowQueryContextMaxLength"})
        self.assertTrue(config["apiBaseUrl"].startswith("/"))

    def test_honest_executions_list_gap(self):
        self.assertIn("EXECUTIONS_LIST_UNSUPPORTED", CLIENT_JS)
        self.assertIn("supportedByContract: false", CLIENT_JS)


@unittest.skipUnless(shutil.which("node"), "node not available")
class ClientNodeTests(unittest.TestCase):
    def test_client_behavior_under_node(self):
        result = subprocess.run(
            ["node", "-e", NODE_SCRIPT,
             str(ROOT / "frontend/api-client.js")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ok", result.stdout)


class GateTests(unittest.TestCase):
    def test_empty_is_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = make_platform(tmp).gate()
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")
        self.assertEqual(gate["cost"], 0.0)

    def test_full_declaration_ready_and_replays(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = make_platform(tmp)
            gate = platform.declare(full_payload())
            self.assertTrue(gate["ready"], gate)
            self.assertEqual(gate["covered"], len(ALL_TOPICS))
            self.assertTrue(make_platform(tmp).gate()["ready"])

    def test_missing_topic_and_validation_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = full_payload(validated_issue_102=False)
            del payload["topics"]["get_executions"]
            gate = make_platform(tmp).declare(payload)
        self.assertFalse(gate["ready"])
        joined = " ".join(gate["blockers"])
        self.assertIn("get_executions", joined)
        self.assertIn("validated_issue_102", joined)

    def test_independent_approval_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = make_platform(tmp).declare(
                full_payload(approved_by="dev-a"))
        self.assertFalse(gate["ready"])

    def test_secret_field_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                make_platform(tmp).declare(
                    full_payload(api_key="fake-test-value"))

    def test_unknown_topic_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = full_payload()
            payload["topics"]["invented"] = "docs/x.md"
            with self.assertRaises(ValueError):
                make_platform(tmp).declare(payload)


if __name__ == "__main__":
    unittest.main()
