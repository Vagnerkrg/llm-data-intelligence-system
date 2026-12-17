/* UI integration fixtures & mocks — issue #112.
 * Deterministic, dependency-free fakes for the public V1.29 contract.
 * No network, no real credential, no backend-internal access: the fake
 * transport only answers the routes the API Client (#103) declares.
 */
"use strict";

var EXECUTION_ID = "exec-1";
var CORRELATION_ID = "corr-1";
var SENSITIVE = "sk-" + "a".repeat(24);

function executionPayload(overrides) {
  return Object.assign({
    execution_id: EXECUTION_ID, status: "completed",
    created_at: "2026-12-06T08:00:00Z",
    started_at: "2026-12-06T08:00:01Z",
    finished_at: "2026-12-06T08:00:03Z", duration_ms: 4820,
    correlation_id: CORRELATION_ID,
    metadata: { correlation_id: CORRELATION_ID, source: "ui" },
    result: { answer: "Resposta final", data: {}, metadata: {} },
    error: null,
  }, overrides || {});
}

function cognitivePayload(status) {
  var stages = ["reasoning", "planning", "execution", "memory",
    "knowledge", "evaluation", "learning", "evolution", "adaptation"];
  var body = { execution_id: EXECUTION_ID,
    execution_status: status || "completed" };
  stages.forEach(function (stage) {
    body[stage] = { status: "completed" };
  });
  return body;
}

function tracePayload() {
  var stages = ["reasoning", "planning", "execution", "evaluation",
    "learning", "evolution"];
  return {
    execution_id: EXECUTION_ID, status: "completed",
    correlation_id: CORRELATION_ID,
    events: stages.map(function (stage, index) {
      return {
        event_id: "ev-" + (index + 1), execution_id: EXECUTION_ID,
        event_type: "stage", component: "runtime", stage: stage,
        status: "completed",
        timestamp: "2026-12-06T08:00:0" + index + "Z",
        metadata: { correlation_id: CORRELATION_ID },
      };
    }),
    metrics: [], errors: [],
  };
}

function memoryPayload() {
  return { execution_id: EXECUTION_ID, total: 1, items: [{
    id: "m-1",
    content: "fato lembrado pessoa@example.com " + SENSITIVE,
    relevance: 0.5, source: { name: "memória" },
    metadata: { retrieved_at: "2026-12-06T08:00:02Z" },
  }] };
}

function knowledgePayload() {
  return { execution_id: EXECUTION_ID, total: 1, items: [{
    id: "k-1", source: "documento", relevance: 0.9,
    metadata: { title: "Documento declarado" },
  }] };
}

function learningPayload() {
  return { execution_id: EXECUTION_ID,
    signals: [{ id: "s1", signal_type: "positive", confidence: 0.9,
      provenance: { source: "cognitive evaluation" },
      timestamp: "2026-12-06T08:00:02Z", metadata: {} }],
    outcomes: [{ id: "o1", outcome_type: "knowledge", success: true,
      confidence: 0.8, provenance: {}, metadata: {} }] };
}

function evolutionPayload() {
  return { execution_id: EXECUTION_ID,
    decisions: [{ id: "d1", decision_type: "adapt", trigger: "drift",
      confidence: 0.7, provenance: {}, metadata: {} }],
    adaptations: [{ id: "a1", applied: true,
      adaptation_type: "prompt", result: { summary: "ok" },
      provenance: {}, metadata: {} }] };
}

function errorBody(status) {
  var codes = { 400: "VALIDATION_ERROR", 401: "AUTHENTICATION_REQUIRED",
    403: "FORBIDDEN", 404: "EXECUTION_NOT_FOUND",
    422: "VALIDATION_ERROR", 429: "TOO_MANY_REQUESTS",
    500: "INTERNAL_ERROR", 503: "SERVICE_UNAVAILABLE" };
  var categories = { 400: "validation", 401: "authentication",
    403: "authorization", 404: "not_found", 422: "validation",
    429: "rate_limit", 500: "internal", 503: "infrastructure" };
  return { error: { code: codes[status] || "ERROR",
    category: categories[status] || "internal",
    message: "internal detail must not render", severity: "error",
    execution_id: EXECUTION_ID, correlation_id: CORRELATION_ID,
    details: {} } };
}

function response(status, body) {
  return { status: status, body: JSON.stringify(body),
    headers: { "x-correlation-id": CORRELATION_ID,
      "x-execution-id": EXECUTION_ID } };
}

/* Fake transport: records requests, answers declared routes only.
 * options.failures maps a path suffix to an HTTP status (or "network"
 * / "timeout"-style rejection) for error-flow scenarios. */
function createFakeTransport(options) {
  options = options || {};
  var failures = options.failures || {};
  var requests = [];
  var transport = async function (request) {
    requests.push(request);
    var url = request.url.split("?")[0];
    for (var suffix in failures) {
      if (url.includes(suffix)) {
        var failure = failures[suffix];
        if (failure === "network") {
          throw new TypeError("fetch failed");
        }
        return response(failure, errorBody(failure));
      }
    }
    if (request.method === "POST" && url.endsWith("/ask")) {
      return response(200, executionPayload({ status: "running",
        finished_at: null, duration_ms: null, result: null }));
    }
    if (url.endsWith("/trace")) return response(200, tracePayload());
    if (url.endsWith("/cognitive-state")) {
      return response(200, cognitivePayload());
    }
    if (url.endsWith("/memory")) return response(200, memoryPayload());
    if (url.endsWith("/knowledge")) {
      return response(200, knowledgePayload());
    }
    if (url.endsWith("/learning")) {
      return response(200, learningPayload());
    }
    if (url.endsWith("/evolution")) {
      return response(200, evolutionPayload());
    }
    if (url === "/health") {
      return response(200, { status: "healthy", app: "llm",
        version: "1.29.0", environment: "development" });
    }
    if (url.endsWith("/executions")) {
      return response(200, { items: [executionPayload()], total: 1 });
    }
    if (url.indexOf("/executions/") >= 0) {
      return response(200, executionPayload());
    }
    return response(404, errorBody(404));
  };
  transport.requests = requests;
  return transport;
}

/* Mock authentication provider (#104): backend-declared identity and
 * scopes only; never a credential value. */
function createAuthProvider(scopes) {
  return {
    restore: async function () {
      return { identity: { id: "u-1", displayName: "Usuário Teste" },
        scopes: scopes || ["read", "execute"] };
    },
    logout: async function () {},
  };
}

module.exports = {
  EXECUTION_ID: EXECUTION_ID,
  CORRELATION_ID: CORRELATION_ID,
  SENSITIVE: SENSITIVE,
  executionPayload: executionPayload,
  cognitivePayload: cognitivePayload,
  tracePayload: tracePayload,
  memoryPayload: memoryPayload,
  knowledgePayload: knowledgePayload,
  learningPayload: learningPayload,
  evolutionPayload: evolutionPayload,
  errorBody: errorBody,
  response: response,
  createFakeTransport: createFakeTransport,
  createAuthProvider: createAuthProvider,
};
