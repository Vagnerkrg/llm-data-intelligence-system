/* API Client Layer — issue #103.
 *
 * The only frontend layer allowed to perform HTTP. Components consume
 * typed domain models from this client and never call fetch directly.
 * The client knows the public V1.29 API/UI contract, not backend
 * internals. It stores no credential: an injected auth provider may
 * supply headers from an httpOnly session flow or in-memory state, and
 * those values are never logged, persisted or copied into errors.
 */
"use strict";

(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.LlmApiClient = api;
  }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY_PATTERN =
    /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var SAFE_RESPONSE_HEADERS = [
    "content-type", "retry-after", "x-correlation-id", "x-execution-id",
    "x-request-id",
  ];
  var AUTH_HEADERS = ["authorization", "x-api-key"];
  var EXECUTION_STATUSES = [
    "pending", "running", "completed", "failed", "cancelled",
  ];
  var COGNITIVE_STAGES = [
    "reasoning", "planning", "execution", "memory", "knowledge",
    "evaluation", "learning", "evolution", "adaptation",
  ];
  var ERROR_KINDS = [
    "validation", "authentication", "authorization", "not_found",
    "conflict", "rate_limit", "timeout", "infrastructure", "network",
    "cancelled", "contract", "unexpected",
  ];
  var ENDPOINTS = Object.freeze({
    ask: Object.freeze({ method: "POST", path: "/ask", scope: "execute" }),
    executions: Object.freeze({
      method: "GET", path: "/executions", scope: "read",
      supportedByContract: false,
    }),
    execution: Object.freeze({
      method: "GET", path: "/executions/{execution_id}", scope: "read",
    }),
    trace: Object.freeze({
      method: "GET", path: "/executions/{execution_id}/trace", scope: "read",
    }),
    cognitiveState: Object.freeze({
      method: "GET",
      path: "/executions/{execution_id}/cognitive-state", scope: "read",
    }),
    memory: Object.freeze({
      method: "GET", path: "/executions/{execution_id}/memory", scope: "read",
    }),
    knowledge: Object.freeze({
      method: "GET",
      path: "/executions/{execution_id}/knowledge", scope: "read",
    }),
    learning: Object.freeze({
      method: "GET",
      path: "/executions/{execution_id}/learning", scope: "read",
    }),
    evolution: Object.freeze({
      method: "GET",
      path: "/executions/{execution_id}/evolution", scope: "read",
    }),
    systemStatus: Object.freeze({
      method: "GET", path: "/health", scope: "public",
    }),
  });

  var DEFAULT_CONFIG = Object.freeze({
    baseUrl: "/api/v1",
    healthUrl: null,
    apiVersion: "v1",
    timeoutMs: 30000,
    retry: Object.freeze({
      maxAttempts: 3,
      baseDelayMs: 250,
      maxDelayMs: 5000,
    }),
    executionsListPath: null,
  });

  function ApiClientError(options) {
    options = options || {};
    this.name = "ApiClientError";
    this.kind = ERROR_KINDS.indexOf(options.kind) >= 0
      ? options.kind : "unexpected";
    this.code = safeCode(options.code) || "API_CLIENT_ERROR";
    this.status = Number.isInteger(options.status) ? options.status : null;
    this.message = safeMessage(options.message) ||
      "Não foi possível concluir a solicitação.";
    this.correlationId = safeId(options.correlationId);
    this.executionId = safeId(options.executionId);
    this.details = sanitizeValue(options.details || {}, 0);
    this.retryable = Boolean(options.retryable);
    this.attempts = Number.isInteger(options.attempts)
      ? options.attempts : 0;
    if (Error.captureStackTrace) {
      Error.captureStackTrace(this, ApiClientError);
    }
  }
  ApiClientError.prototype = Object.create(Error.prototype);
  ApiClientError.prototype.constructor = ApiClientError;
  ApiClientError.prototype.toJSON = function () {
    return {
      name: this.name,
      kind: this.kind,
      code: this.code,
      status: this.status,
      message: this.message,
      correlationId: this.correlationId,
      executionId: this.executionId,
      details: this.details,
      retryable: this.retryable,
      attempts: this.attempts,
    };
  };

  function isPlainObject(value) {
    return Boolean(value) && typeof value === "object" &&
      !Array.isArray(value);
  }

  function safeCode(value) {
    if (typeof value !== "string") { return null; }
    var code = value.trim().toUpperCase();
    return /^[A-Z0-9_.-]{1,80}$/.test(code) ? code : null;
  }

  function safeId(value) {
    if (typeof value !== "string") { return null; }
    var id = value.trim();
    return id && id.length <= 200 && !/[\u0000-\u001f\u007f]/.test(id)
      ? id : null;
  }

  function safeMessage(value) {
    if (typeof value !== "string") { return null; }
    var message = value.replace(/[\u0000-\u001f\u007f]/g, " ").trim();
    if (!message) { return null; }
    // Backend messages are public by contract, but never reflect values
    // that look like credentials or stack traces into the UI.
    if (/(bearer\s+\S+|sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{12,}|traceback|stack trace)/i
        .test(message)) {
      return null;
    }
    return message.slice(0, 500);
  }

  function sanitizeValue(value, depth) {
    if (depth > 4) { return null; }
    if (value === null || typeof value === "boolean") { return value; }
    if (typeof value === "number") {
      return Number.isFinite(value) ? value : null;
    }
    if (typeof value === "string") {
      return safeMessage(value) || value.slice(0, 500);
    }
    if (Array.isArray(value)) {
      return value.slice(0, 50).map(function (item) {
        return sanitizeValue(item, depth + 1);
      });
    }
    if (isPlainObject(value)) {
      var result = {};
      Object.keys(value).slice(0, 50).forEach(function (key) {
        if (SECRET_KEY_PATTERN.test(key)) { return; }
        result[key] = sanitizeValue(value[key], depth + 1);
      });
      return result;
    }
    return null;
  }

  function rejectSecretKeys(value, path) {
    if (Array.isArray(value)) {
      value.forEach(function (item, index) {
        rejectSecretKeys(item, path + "[" + index + "]");
      });
      return;
    }
    if (!isPlainObject(value)) { return; }
    Object.keys(value).forEach(function (key) {
      if (SECRET_KEY_PATTERN.test(key)) {
        throw new ApiClientError({
          kind: "validation",
          code: "SECRET_IN_FRONTEND_PAYLOAD",
          message: "A solicitação contém um campo que não pode ser " +
            "enviado pela interface.",
          details: { field: path ? path + "." + key : key },
        });
      }
      rejectSecretKeys(value[key], path ? path + "." + key : key);
    });
  }

  function validateUrl(value, field) {
    if (typeof value !== "string" || !value.trim()) {
      throw new ApiClientError({
        kind: "validation", code: "INVALID_API_CONFIGURATION",
        message: "Configuração da API inválida.",
        details: { field: field },
      });
    }
    var url = value.trim();
    var relative = url.charAt(0) === "/" && url.charAt(1) !== "/";
    var https = url.indexOf("https://") === 0;
    if ((!relative && !https) || url.indexOf("@") >= 0 ||
        url.indexOf("?") >= 0 || url.indexOf("#") >= 0 ||
        /[\s\u0000-\u001f\u007f\\]/.test(url)) {
      throw new ApiClientError({
        kind: "validation", code: "INVALID_API_CONFIGURATION",
        message: "Configuração da API inválida.",
        details: { field: field },
      });
    }
    return url.replace(/\/+$/, "") || "/";
  }

  function boundedInteger(value, fallback, min, max, field) {
    if (value === undefined || value === null) { return fallback; }
    if (!Number.isInteger(value) || value < min || value > max) {
      throw new ApiClientError({
        kind: "validation", code: "INVALID_API_CONFIGURATION",
        message: "Configuração da API inválida.",
        details: { field: field },
      });
    }
    return value;
  }

  function deriveHealthUrl(baseUrl) {
    if (baseUrl === "/api/v1") { return "/health"; }
    if (/\/api\/v1$/.test(baseUrl)) {
      return baseUrl.replace(/\/api\/v1$/, "/health");
    }
    return "/health";
  }

  function validateConfig(raw) {
    raw = raw || {};
    if (!isPlainObject(raw)) {
      throw new ApiClientError({
        kind: "validation", code: "INVALID_API_CONFIGURATION",
        message: "Configuração da API inválida.",
      });
    }
    rejectSecretKeys(raw, "config");
    var retry = isPlainObject(raw.retry) ? raw.retry : {};
    var baseUrl = validateUrl(
      raw.baseUrl || raw.apiBaseUrl || DEFAULT_CONFIG.baseUrl, "baseUrl");
    var healthUrl = raw.healthUrl
      ? validateUrl(raw.healthUrl, "healthUrl") : deriveHealthUrl(baseUrl);
    var executionsListPath = null;
    if (raw.executionsListPath) {
      executionsListPath = validateUrl(
        raw.executionsListPath, "executionsListPath");
      if (executionsListPath.charAt(0) !== "/") {
        throw new ApiClientError({
          kind: "validation", code: "INVALID_API_CONFIGURATION",
          message: "Configuração da API inválida.",
          details: { field: "executionsListPath" },
        });
      }
    }
    var apiVersion = raw.apiVersion || DEFAULT_CONFIG.apiVersion;
    if (!/^v[0-9]+$/.test(apiVersion)) {
      throw new ApiClientError({
        kind: "validation", code: "INVALID_API_CONFIGURATION",
        message: "Configuração da API inválida.",
        details: { field: "apiVersion" },
      });
    }
    return Object.freeze({
      baseUrl: baseUrl,
      healthUrl: healthUrl,
      apiVersion: apiVersion,
      timeoutMs: boundedInteger(
        raw.timeoutMs, DEFAULT_CONFIG.timeoutMs, 100, 120000, "timeoutMs"),
      retry: Object.freeze({
        maxAttempts: boundedInteger(
          retry.maxAttempts, DEFAULT_CONFIG.retry.maxAttempts,
          1, 4, "retry.maxAttempts"),
        baseDelayMs: boundedInteger(
          retry.baseDelayMs, DEFAULT_CONFIG.retry.baseDelayMs,
          0, 10000, "retry.baseDelayMs"),
        maxDelayMs: boundedInteger(
          retry.maxDelayMs, DEFAULT_CONFIG.retry.maxDelayMs,
          0, 30000, "retry.maxDelayMs"),
      }),
      executionsListPath: executionsListPath,
    });
  }

  var correlationCounter = 0;
  function generateCorrelationId() {
    if (typeof crypto !== "undefined" && crypto.randomUUID) {
      return crypto.randomUUID();
    }
    correlationCounter += 1;
    return "ui-" + Date.now().toString(36) + "-" +
      correlationCounter.toString(36) + "-" +
      Math.random().toString(36).slice(2, 10);
  }

  function normalizeHeaders(headers) {
    var result = {};
    if (!headers) { return result; }
    if (typeof headers.forEach === "function") {
      headers.forEach(function (value, key) {
        result[String(key).toLowerCase()] = String(value);
      });
      return result;
    }
    if (Array.isArray(headers)) {
      headers.forEach(function (pair) {
        if (Array.isArray(pair) && pair.length >= 2) {
          result[String(pair[0]).toLowerCase()] = String(pair[1]);
        }
      });
      return result;
    }
    if (isPlainObject(headers)) {
      Object.keys(headers).forEach(function (key) {
        result[key.toLowerCase()] = String(headers[key]);
      });
    }
    return result;
  }

  function safeResponseHeaders(headers) {
    var normalized = normalizeHeaders(headers);
    var result = {};
    SAFE_RESPONSE_HEADERS.forEach(function (name) {
      if (normalized[name] !== undefined) {
        result[name] = normalized[name].slice(0, 500);
      }
    });
    return result;
  }

  function parseResponseBody(response) {
    var body = response ? response.body : null;
    if (body === undefined && response && response.data !== undefined) {
      body = response.data;
    }
    if (body === null || body === undefined || body === "") { return null; }
    if (typeof body === "string") {
      try {
        return JSON.parse(body);
      } catch (error) {
        throw new ApiClientError({
          kind: "contract", code: "INVALID_API_RESPONSE",
          status: response.status,
          message: "A API retornou uma resposta inválida.",
        });
      }
    }
    return body;
  }

  function errorKindForStatus(status, category) {
    if (category === "validation") { return "validation"; }
    if (category === "authentication") { return "authentication"; }
    if (category === "authorization") { return "authorization"; }
    if (category === "not_found") { return "not_found"; }
    if (category === "conflict") { return "conflict"; }
    if (category === "rate_limit") { return "rate_limit"; }
    if (category === "timeout") { return "timeout"; }
    if (category === "infrastructure") { return "infrastructure"; }
    if (status === 400 || status === 422) { return "validation"; }
    if (status === 401) { return "authentication"; }
    if (status === 403) { return "authorization"; }
    if (status === 404) { return "not_found"; }
    if (status === 409) { return "conflict"; }
    if (status === 429) { return "rate_limit"; }
    if (status === 408 || status === 504) { return "timeout"; }
    if (status === 502 || status === 503) { return "infrastructure"; }
    return "unexpected";
  }

  function defaultErrorMessage(kind) {
    var messages = {
      validation: "Verifique os dados informados e tente novamente.",
      authentication: "Sua sessão não está autenticada. Entre novamente.",
      authorization: "Você não tem permissão para esta operação.",
      not_found: "O recurso solicitado não foi encontrado.",
      conflict: "A operação entrou em conflito com o estado atual.",
      rate_limit: "Muitas solicitações. Aguarde e tente novamente.",
      timeout: "A solicitação demorou demais. Tente novamente.",
      infrastructure: "O serviço está temporariamente indisponível.",
      network: "Não foi possível conectar ao serviço.",
      cancelled: "A solicitação foi cancelada.",
      contract: "A API retornou uma resposta incompatível.",
      unexpected: "Não foi possível concluir a solicitação.",
    };
    return messages[kind] || messages.unexpected;
  }

  function mapHttpError(response, body, context) {
    var detail = isPlainObject(body) && isPlainObject(body.error)
      ? body.error : {};
    // Tolerate the older {detail:{error,message}} shape without leaking it.
    if (!detail.code && isPlainObject(body) && isPlainObject(body.detail)) {
      detail = {
        code: body.detail.error,
        message: body.detail.message,
        details: {},
      };
    }
    var kind = errorKindForStatus(response.status, detail.category);
    var details = sanitizeValue(detail.details || {}, 0);
    if (kind === "validation" && isPlainObject(details) &&
        Array.isArray(details.errors)) {
      details = {
        errors: details.errors.slice(0, 20).map(function (item) {
          item = isPlainObject(item) ? item : {};
          return {
            location: Array.isArray(item.location)
              ? item.location.slice(0, 10).map(String) : [],
            type: safeCode(item.type) || "validation",
            message: safeMessage(item.message) ||
              "Valor inválido.",
          };
        }),
      };
    }
    return new ApiClientError({
      kind: kind,
      code: safeCode(detail.code) || ("HTTP_" + response.status),
      status: response.status,
      // Prefer a stable local message; backend detail stays structured.
      message: defaultErrorMessage(kind),
      correlationId: safeId(detail.correlation_id) ||
        context.correlationId,
      executionId: safeId(detail.execution_id) || context.executionId,
      details: details,
      retryable: [429, 502, 503, 504].indexOf(response.status) >= 0,
    });
  }

  function contractError(message, context) {
    return new ApiClientError({
      kind: "contract",
      code: "INVALID_API_RESPONSE",
      message: message || "A API retornou uma resposta incompatível.",
      correlationId: context && context.correlationId,
      executionId: context && context.executionId,
    });
  }

  function requireObject(value, context) {
    if (!isPlainObject(value)) { throw contractError(null, context); }
    return value;
  }

  function optionalString(value) {
    return typeof value === "string" && value.trim()
      ? value : null;
  }

  function optionalNumber(value) {
    return typeof value === "number" && Number.isFinite(value)
      ? value : null;
  }

  function arrayOf(value) {
    return Array.isArray(value) ? value : [];
  }

  function normalizeExecution(raw, context) {
    var data = requireObject(raw, context);
    var executionId = safeId(data.execution_id);
    var status = data.status;
    if (!executionId || EXECUTION_STATUSES.indexOf(status) < 0) {
      throw contractError(null, context);
    }
    var result = isPlainObject(data.result) ? {
      answer: optionalString(data.result.answer),
      data: sanitizeValue(data.result.data || {}, 0),
      metadata: sanitizeValue(data.result.metadata || {}, 0),
    } : null;
    var error = isPlainObject(data.error) ? {
      code: safeCode(data.error.code) || "EXECUTION_ERROR",
      message: safeMessage(data.error.message) ||
        "A execução falhou.",
      details: sanitizeValue(data.error.details || {}, 0),
    } : null;
    return {
      executionId: executionId,
      status: status,
      createdAt: optionalString(data.created_at),
      startedAt: optionalString(data.started_at),
      finishedAt: optionalString(data.finished_at),
      durationMs: optionalNumber(data.duration_ms),
      correlationId: safeId(data.correlation_id) ||
        (isPlainObject(data.metadata)
          ? safeId(data.metadata.correlation_id) : null) ||
        context.correlationId,
      metadata: sanitizeValue(data.metadata || {}, 0),
      result: result,
      error: error,
    };
  }

  function normalizeTrace(raw, context) {
    var data = requireObject(raw, context);
    var executionId = safeId(data.execution_id);
    if (!executionId || EXECUTION_STATUSES.indexOf(data.status) < 0) {
      throw contractError(null, context);
    }
    return {
      executionId: executionId,
      status: data.status,
      startedAt: optionalString(data.started_at),
      finishedAt: optionalString(data.finished_at),
      durationMs: optionalNumber(data.duration_ms),
      state: sanitizeValue(data.state || null, 0),
      events: arrayOf(data.events).map(function (event) {
        event = isPlainObject(event) ? event : {};
        return {
          eventId: safeId(event.event_id),
          executionId: safeId(event.execution_id) || executionId,
          eventType: optionalString(event.event_type),
          timestamp: optionalString(event.timestamp),
          component: optionalString(event.component),
          stage: optionalString(event.stage),
          status: EXECUTION_STATUSES.indexOf(event.status) >= 0
            ? event.status : null,
          metadata: sanitizeValue(event.metadata || {}, 0),
        };
      }),
      metrics: arrayOf(data.metrics).map(function (metric) {
        metric = isPlainObject(metric) ? metric : {};
        return {
          name: optionalString(metric.metric_name),
          value: optionalNumber(metric.value),
          unit: optionalString(metric.unit),
          timestamp: optionalString(metric.timestamp),
          executionId: safeId(metric.execution_id) || executionId,
          component: optionalString(metric.component),
          type: optionalString(metric.metric_type),
          metadata: sanitizeValue(metric.metadata || {}, 0),
        };
      }),
      errors: arrayOf(data.errors).map(function (error) {
        error = isPlainObject(error) ? error : {};
        return {
          errorId: safeId(error.error_id),
          executionId: safeId(error.execution_id) || executionId,
          timestamp: optionalString(error.timestamp),
          component: optionalString(error.component),
          stage: optionalString(error.stage),
          severity: optionalString(error.severity),
          errorType: optionalString(error.error_type),
          message: safeMessage(error.message) || "Erro na execução.",
          recoverable: Boolean(error.recoverable),
          metadata: sanitizeValue(error.metadata || {}, 0),
        };
      }),
    };
  }

  function normalizeCognitiveState(raw, context) {
    var data = requireObject(raw, context);
    var executionId = safeId(data.execution_id);
    if (!executionId ||
        EXECUTION_STATUSES.indexOf(data.execution_status) < 0) {
      throw contractError(null, context);
    }
    var stages = {};
    COGNITIVE_STAGES.forEach(function (stage) {
      var value = isPlainObject(data[stage]) ? data[stage] : {};
      stages[stage] = {
        status: optionalString(value.status) || "not_started",
        component: optionalString(value.component),
        stage: optionalString(value.stage) || stage,
        startedAt: optionalString(value.started_at),
        completedAt: optionalString(value.completed_at),
        durationMs: optionalNumber(value.duration_ms),
        result: sanitizeValue(value.result || {}, 0),
        metadata: sanitizeValue(value.metadata || {}, 0),
      };
    });
    return {
      executionId: executionId,
      executionStatus: data.execution_status,
      stages: stages,
    };
  }

  function normalizeItems(raw, context, itemNormalizer) {
    var data = requireObject(raw, context);
    var executionId = safeId(data.execution_id);
    if (!executionId) { throw contractError(null, context); }
    var items = arrayOf(data.items).map(itemNormalizer);
    return {
      executionId: executionId,
      items: items,
      total: Number.isInteger(data.total) && data.total >= 0
        ? data.total : items.length,
      metadata: sanitizeValue(data.metadata || {}, 0),
    };
  }

  function normalizeMemory(raw, context) {
    return normalizeItems(raw, context, function (item) {
      item = isPlainObject(item) ? item : {};
      return {
        id: safeId(item.id),
        content: optionalString(item.content),
        relevance: optionalNumber(item.relevance),
        source: sanitizeValue(item.source || {}, 0),
        metadata: sanitizeValue(item.metadata || {}, 0),
      };
    });
  }

  function normalizeKnowledge(raw, context) {
    return normalizeItems(raw, context, function (item) {
      item = isPlainObject(item) ? item : {};
      return {
        id: safeId(item.id),
        source: optionalString(item.source),
        relevance: optionalNumber(item.relevance),
        metadata: sanitizeValue(item.metadata || {}, 0),
      };
    });
  }

  function normalizeLearning(raw, context) {
    var data = requireObject(raw, context);
    var executionId = safeId(data.execution_id);
    if (!executionId) { throw contractError(null, context); }
    return {
      executionId: executionId,
      signals: arrayOf(data.signals).map(function (signal) {
        signal = isPlainObject(signal) ? signal : {};
        return {
          id: safeId(signal.id),
          signalType: optionalString(signal.signal_type),
          confidence: optionalNumber(signal.confidence),
          provenance: sanitizeValue(signal.provenance || {}, 0),
          timestamp: optionalString(signal.timestamp),
          metadata: sanitizeValue(signal.metadata || {}, 0),
        };
      }),
      outcomes: arrayOf(data.outcomes).map(function (outcome) {
        outcome = isPlainObject(outcome) ? outcome : {};
        return {
          id: safeId(outcome.id),
          outcomeType: optionalString(outcome.outcome_type),
          success: typeof outcome.success === "boolean"
            ? outcome.success : null,
          confidence: optionalNumber(outcome.confidence),
          provenance: sanitizeValue(outcome.provenance || {}, 0),
          timestamp: optionalString(outcome.timestamp),
          metadata: sanitizeValue(outcome.metadata || {}, 0),
        };
      }),
      metadata: sanitizeValue(data.metadata || {}, 0),
    };
  }

  function normalizeEvolution(raw, context) {
    var data = requireObject(raw, context);
    var executionId = safeId(data.execution_id);
    if (!executionId) { throw contractError(null, context); }
    return {
      executionId: executionId,
      decisions: arrayOf(data.decisions).map(function (decision) {
        decision = isPlainObject(decision) ? decision : {};
        return {
          id: safeId(decision.id),
          decisionType: optionalString(decision.decision_type),
          trigger: optionalString(decision.trigger),
          confidence: optionalNumber(decision.confidence),
          provenance: sanitizeValue(decision.provenance || {}, 0),
          timestamp: optionalString(decision.timestamp),
          metadata: sanitizeValue(decision.metadata || {}, 0),
        };
      }),
      adaptations: arrayOf(data.adaptations).map(function (adaptation) {
        adaptation = isPlainObject(adaptation) ? adaptation : {};
        return {
          id: safeId(adaptation.id),
          applied: Boolean(adaptation.applied),
          adaptationType: optionalString(adaptation.adaptation_type),
          result: sanitizeValue(adaptation.result || {}, 0),
          provenance: sanitizeValue(adaptation.provenance || {}, 0),
          timestamp: optionalString(adaptation.timestamp),
          metadata: sanitizeValue(adaptation.metadata || {}, 0),
        };
      }),
      metadata: sanitizeValue(data.metadata || {}, 0),
    };
  }

  function normalizeSystemStatus(raw, context) {
    var data = requireObject(raw, context);
    var status = optionalString(data.status);
    if (!status) { throw contractError(null, context); }
    return {
      status: status,
      app: optionalString(data.app),
      version: optionalString(data.version),
      environment: optionalString(data.environment),
    };
  }

  function normalizeExecutionList(raw, context) {
    var data = Array.isArray(raw) ? { items: raw } : requireObject(raw, context);
    var items = arrayOf(data.items || data.executions).map(function (item) {
      return normalizeExecution(item, context);
    });
    return {
      items: items,
      total: Number.isInteger(data.total) && data.total >= 0
        ? data.total : items.length,
      metadata: sanitizeValue(data.metadata || {}, 0),
    };
  }

  function createFetchTransport(fetchImpl) {
    var impl = fetchImpl ||
      (typeof fetch !== "undefined" ? fetch : null);
    if (typeof impl !== "function") {
      throw new ApiClientError({
        kind: "contract", code: "TRANSPORT_UNAVAILABLE",
        message: "Transporte HTTP indisponível nesta interface.",
      });
    }
    return function fetchTransport(request) {
      return impl(request.url, {
        method: request.method,
        headers: request.headers,
        body: request.body === null || request.body === undefined
          ? undefined : JSON.stringify(request.body),
        credentials: "same-origin",
        signal: request.signal,
      }).then(function (response) {
        return response.text().then(function (text) {
          return {
            status: response.status,
            headers: response.headers,
            body: text,
          };
        });
      });
    };
  }

  function buildUrl(baseUrl, path, query) {
    var url = path.charAt(0) === "/" && baseUrl !== "/"
      ? baseUrl + path : path;
    if (isPlainObject(query)) {
      var pairs = [];
      Object.keys(query).forEach(function (key) {
        var value = query[key];
        if (value === undefined || value === null) { return; }
        if (SECRET_KEY_PATTERN.test(key)) {
          throw new ApiClientError({
            kind: "validation", code: "SECRET_IN_FRONTEND_PAYLOAD",
            message: "A solicitação contém um campo que não pode ser " +
              "enviado pela interface.",
          });
        }
        pairs.push(encodeURIComponent(key) + "=" +
          encodeURIComponent(String(value)));
      });
      if (pairs.length) { url += "?" + pairs.join("&"); }
    }
    return url;
  }

  function validateExecutionId(executionId) {
    var id = safeId(executionId);
    if (!id || id.indexOf("/") >= 0 || id.indexOf("\\") >= 0) {
      throw new ApiClientError({
        kind: "validation", code: "INVALID_EXECUTION_ID",
        message: "Identificador de execução inválido.",
      });
    }
    return id;
  }

  function createApiClient(options) {
    options = options || {};
    var config = validateConfig(options.config || options);
    var transport = options.transport || createFetchTransport(options.fetch);
    if (typeof transport !== "function") {
      throw new ApiClientError({
        kind: "contract", code: "TRANSPORT_UNAVAILABLE",
        message: "Transporte HTTP indisponível nesta interface.",
      });
    }
    var authProvider = options.authProvider || null;
    var hooks = isPlainObject(options.hooks) ? options.hooks : {};
    var sleep = typeof options.sleep === "function"
      ? options.sleep : function (ms) {
          return new Promise(function (resolve) {
            setTimeout(resolve, ms);
          });
        };
    var pending = 0;

    function emit(name, payload) {
      var hook = hooks[name];
      if (typeof hook !== "function") { return; }
      try { hook(payload); } catch (error) { /* UI hooks never break API. */ }
    }

    function authState() {
      if (!authProvider) { return null; }
      if (typeof authProvider.getAuthState === "function") {
        return authProvider.getAuthState();
      }
      if (typeof authProvider.getState === "function") {
        return authProvider.getState();
      }
      return null;
    }

    function assertAuthorized(scope) {
      if (scope === "public") { return; }
      var state = authState();
      if (!isPlainObject(state)) { return; }
      if (state.authenticated === false) {
        throw new ApiClientError({
          kind: "authentication", code: "AUTHENTICATION_REQUIRED",
          status: 401, message: defaultErrorMessage("authentication"),
        });
      }
      var scopes = Array.isArray(state.scopes) ? state.scopes : null;
      var allowed = scope === "execute"
        ? state.canExecute : state.canRead;
      if (allowed === false ||
          (scopes && scopes.indexOf(scope) < 0 &&
           !(scope === "read" && scopes.indexOf("execute") >= 0))) {
        throw new ApiClientError({
          kind: "authorization", code: "FORBIDDEN", status: 403,
          message: defaultErrorMessage("authorization"),
        });
      }
    }

    function resolveAuthHeaders() {
      if (!authProvider) { return Promise.resolve({}); }
      var provider = typeof authProvider === "function"
        ? authProvider
        : authProvider.getAuthHeaders || authProvider.getHeaders;
      if (typeof provider !== "function") {
        return Promise.resolve({});
      }
      return Promise.resolve(provider.call(authProvider)).then(function (raw) {
        var headers = {};
        if (!raw) { return headers; }
        var normalized = normalizeHeaders(raw);
        Object.keys(normalized).forEach(function (name) {
          // Only the two contract auth headers may be injected. Values
          // stay in this request object and are never copied elsewhere.
          if (AUTH_HEADERS.indexOf(name) >= 0 && normalized[name]) {
            headers[name === "authorization"
              ? "Authorization" : "X-API-Key"] = normalized[name];
          }
        });
        return headers;
      });
    }

    function buildRequest(spec, authHeaders) {
      var headers = {
        "Accept": "application/json",
        "X-Correlation-ID": spec.correlationId,
      };
      if (spec.executionId) {
        headers["X-Execution-ID"] = spec.executionId;
      }
      Object.keys(authHeaders || {}).forEach(function (name) {
        headers[name] = authHeaders[name];
      });
      if (spec.body !== null && spec.body !== undefined) {
        headers["Content-Type"] = "application/json";
      }
      return {
        method: spec.method,
        url: spec.absoluteUrl || buildUrl(
          config.baseUrl, spec.path, spec.query),
        path: spec.path,
        headers: headers,
        body: spec.body === undefined ? null : spec.body,
        correlationId: spec.correlationId,
        executionId: spec.executionId || null,
        signal: spec.signal || null,
      };
    }

    function retryDelay(attempt, error, responseHeaders) {
      var retryAfter = responseHeaders &&
        responseHeaders["retry-after"];
      if (retryAfter) {
        var seconds = Number(retryAfter);
        if (Number.isFinite(seconds) && seconds >= 0) {
          return Math.min(seconds * 1000, config.retry.maxDelayMs);
        }
        var date = Date.parse(retryAfter);
        if (Number.isFinite(date)) {
          return Math.max(0, Math.min(
            date - Date.now(), config.retry.maxDelayMs));
        }
      }
      return Math.min(
        config.retry.baseDelayMs * Math.pow(2, attempt - 1),
        config.retry.maxDelayMs);
    }

    function cancellableSleep(ms, signal) {
      if (!ms) { return Promise.resolve(); }
      if (signal && signal.aborted) {
        return Promise.reject(new ApiClientError({
          kind: "cancelled", code: "REQUEST_CANCELLED",
          message: defaultErrorMessage("cancelled"),
        }));
      }
      return Promise.race([
        sleep(ms),
        new Promise(function (resolve, reject) {
          if (!signal || typeof signal.addEventListener !== "function") {
            return;
          }
          signal.addEventListener("abort", function () {
            reject(new ApiClientError({
              kind: "cancelled", code: "REQUEST_CANCELLED",
              message: defaultErrorMessage("cancelled"),
            }));
          }, { once: true });
        }),
      ]);
    }

    function executeAttempt(request, timeoutMs, externalSignal, context) {
      return new Promise(function (resolve, reject) {
        var controller = typeof AbortController !== "undefined"
          ? new AbortController() : null;
        var settled = false;
        var timedOut = false;
        var cancelled = false;
        function cleanup() {
          clearTimeout(timer);
          if (externalSignal &&
              typeof externalSignal.removeEventListener === "function") {
            externalSignal.removeEventListener("abort", onAbort);
          }
        }
        function finish(callback, value) {
          if (settled) { return; }
          settled = true;
          cleanup();
          callback(value);
        }
        function onAbort() {
          cancelled = true;
          if (controller) { controller.abort(); }
          finish(reject, new ApiClientError({
            kind: "cancelled", code: "REQUEST_CANCELLED",
            message: defaultErrorMessage("cancelled"),
            correlationId: context.correlationId,
            executionId: context.executionId,
          }));
        }
        if (externalSignal && externalSignal.aborted) {
          onAbort();
          return;
        }
        if (externalSignal &&
            typeof externalSignal.addEventListener === "function") {
          externalSignal.addEventListener("abort", onAbort, { once: true });
        }
        var timer = setTimeout(function () {
          timedOut = true;
          if (controller) { controller.abort(); }
          finish(reject, new ApiClientError({
            kind: "timeout", code: "REQUEST_TIMEOUT",
            message: defaultErrorMessage("timeout"),
            correlationId: context.correlationId,
            executionId: context.executionId,
            retryable: true,
          }));
        }, timeoutMs);
        var attemptRequest = Object.assign({}, request, {
          signal: controller ? controller.signal : externalSignal,
        });
        Promise.resolve()
          .then(function () { return transport(attemptRequest); })
          .then(function (response) {
            if (!response || !Number.isInteger(response.status)) {
              finish(reject, contractError(null, context));
              return;
            }
            finish(resolve, response);
          })
          .catch(function (error) {
            if (timedOut || cancelled) { return; }
            if (error instanceof ApiClientError) {
              finish(reject, error);
            } else if (error && error.name === "AbortError") {
              finish(reject, new ApiClientError({
                kind: "cancelled", code: "REQUEST_CANCELLED",
                message: defaultErrorMessage("cancelled"),
                correlationId: context.correlationId,
                executionId: context.executionId,
              }));
            } else {
              finish(reject, new ApiClientError({
                kind: "network", code: "NETWORK_ERROR",
                message: defaultErrorMessage("network"),
                correlationId: context.correlationId,
                executionId: context.executionId,
                retryable: true,
              }));
            }
          });
      });
    }

    function request(spec, callOptions) {
      callOptions = callOptions || {};
      var correlationId = safeId(callOptions.correlationId) ||
        generateCorrelationId();
      var context = {
        correlationId: correlationId,
        executionId: spec.executionId || null,
      };
      var timeoutMs = boundedInteger(
        callOptions.timeoutMs, config.timeoutMs, 100, 120000, "timeoutMs");
      var maxAttempts = spec.method === "GET"
        ? config.retry.maxAttempts : 1;
      pending += 1;
      emit("onLoadingChange", { pending: pending, loading: true });
      emit("onRequestStart", {
        method: spec.method, path: spec.path,
        correlationId: correlationId, executionId: context.executionId,
      });

      function done(error, result) {
        pending = Math.max(0, pending - 1);
        emit("onLoadingChange", {
          pending: pending, loading: pending > 0,
        });
        emit("onRequestEnd", {
          method: spec.method, path: spec.path,
          correlationId: correlationId,
          executionId: context.executionId,
          error: error ? error.toJSON() : null,
        });
        if (error) {
          emit("onError", error.toJSON());
          if (error.kind === "authentication") {
            emit("onAuthenticationError", error.toJSON());
            if (authProvider &&
                typeof authProvider.onAuthenticationError === "function") {
              authProvider.onAuthenticationError(error.toJSON());
            }
          }
          if (error.kind === "authorization") {
            emit("onAuthorizationError", error.toJSON());
            if (authProvider &&
                typeof authProvider.onAuthorizationError === "function") {
              authProvider.onAuthorizationError(error.toJSON());
            }
          }
          throw error;
        }
        return result;
      }

      return Promise.resolve()
        .then(function () {
          assertAuthorized(spec.scope);
          return resolveAuthHeaders();
        })
        .then(function (authHeaders) {
          var built = buildRequest(Object.assign({}, spec, {
            correlationId: correlationId,
          }), authHeaders);
          var attempt = 0;
          function tryOnce() {
            attempt += 1;
            return executeAttempt(
              built, timeoutMs, callOptions.signal, context)
              .then(function (response) {
                var headers = safeResponseHeaders(response.headers);
                var body;
                try {
                  body = parseResponseBody(response);
                } catch (error) {
                  error.attempts = attempt;
                  throw error;
                }
                if (response.status < 200 || response.status >= 300) {
                  var httpError = mapHttpError(response, body, context);
                  httpError.attempts = attempt;
                  if (httpError.retryable && attempt < maxAttempts) {
                    return cancellableSleep(
                      retryDelay(attempt, httpError, headers),
                      callOptions.signal).then(tryOnce);
                  }
                  throw httpError;
                }
                var model;
                try {
                  model = spec.normalize(body, context);
                } catch (error) {
                  if (error instanceof ApiClientError) {
                    error.attempts = attempt;
                  }
                  throw error;
                }
                model.meta = {
                  status: response.status,
                  correlationId: safeId(headers["x-correlation-id"]) ||
                    model.correlationId || correlationId,
                  executionId: safeId(headers["x-execution-id"]) ||
                    model.executionId || context.executionId,
                  attempts: attempt,
                  headers: headers,
                };
                return model;
              })
              .catch(function (error) {
                if (!(error instanceof ApiClientError)) {
                  error = new ApiClientError({
                    kind: "unexpected", code: "API_CLIENT_ERROR",
                    message: defaultErrorMessage("unexpected"),
                    correlationId: correlationId,
                    executionId: context.executionId,
                  });
                }
                error.attempts = error.attempts || attempt;
                if (error.retryable && attempt < maxAttempts &&
                    error.kind !== "cancelled") {
                  return cancellableSleep(
                    retryDelay(attempt, error, null),
                    callOptions.signal).then(tryOnce);
                }
                throw error;
              });
          }
          return tryOnce();
        })
        .then(function (result) { return done(null, result); },
              function (error) { return done(error, null); });
    }

    function executionPath(executionId, suffix) {
      return "/executions/" + encodeURIComponent(
        validateExecutionId(executionId)) + (suffix || "");
    }

    var client = {
      config: config,
      endpoints: ENDPOINTS,
      getPendingCount: function () { return pending; },

      ask: function (input, callOptions) {
        var payload = typeof input === "string" ? { query: input } : input;
        if (!isPlainObject(payload) ||
            typeof payload.query !== "string" ||
            !payload.query.trim() || payload.query.length > 20000) {
          return Promise.reject(new ApiClientError({
            kind: "validation", code: "INVALID_QUERY",
            message: "Informe uma pergunta válida.",
          }));
        }
        var context = isPlainObject(payload.context)
          ? payload.context : {};
        var options = isPlainObject(payload.options)
          ? payload.options : {};
        var metadata = isPlainObject(options.metadata)
          ? Object.assign({}, options.metadata) : {};
        rejectSecretKeys({ context: context, metadata: metadata }, "");
        var correlationId = safeId(callOptions &&
          callOptions.correlationId) || safeId(metadata.correlation_id) ||
          generateCorrelationId();
        metadata.correlation_id = correlationId;
        var body = {
          query: payload.query.trim(),
          context: sanitizeValue(context, 0),
          options: {
            metadata: sanitizeValue(metadata, 0),
          },
        };
        if (options.timeout_ms !== undefined) {
          body.options.timeout_ms = boundedInteger(
            options.timeout_ms, null, 1, 3600000, "options.timeout_ms");
        }
        return request({
          method: "POST", path: ENDPOINTS.ask.path,
          scope: ENDPOINTS.ask.scope, body: body,
          normalize: normalizeExecution,
        }, Object.assign({}, callOptions, {
          correlationId: correlationId,
        }));
      },

      getExecutions: function (query, callOptions) {
        if (!config.executionsListPath) {
          // Honest contract gap: V1.29 has no list endpoint. Never
          // fabricate history or call an invented route.
          return Promise.reject(new ApiClientError({
            kind: "contract",
            code: "EXECUTIONS_LIST_UNSUPPORTED",
            message: "O histórico de execuções ainda não é suportado " +
              "pelo contrato da API.",
          }));
        }
        return request({
          method: "GET", path: config.executionsListPath,
          absoluteUrl: buildUrl("", config.executionsListPath, query),
          scope: "read", query: null,
          normalize: normalizeExecutionList,
        }, callOptions);
      },

      getExecution: function (executionId, callOptions) {
        return request({
          method: "GET", path: executionPath(executionId),
          scope: "read", executionId: validateExecutionId(executionId),
          normalize: normalizeExecution,
        }, callOptions);
      },
      getExecutionTrace: function (executionId, callOptions) {
        return request({
          method: "GET", path: executionPath(executionId, "/trace"),
          scope: "read", executionId: validateExecutionId(executionId),
          normalize: normalizeTrace,
        }, callOptions);
      },
      getCognitiveState: function (executionId, callOptions) {
        return request({
          method: "GET",
          path: executionPath(executionId, "/cognitive-state"),
          scope: "read", executionId: validateExecutionId(executionId),
          normalize: normalizeCognitiveState,
        }, callOptions);
      },
      getMemory: function (executionId, callOptions) {
        return request({
          method: "GET", path: executionPath(executionId, "/memory"),
          scope: "read", executionId: validateExecutionId(executionId),
          normalize: normalizeMemory,
        }, callOptions);
      },
      getKnowledge: function (executionId, callOptions) {
        return request({
          method: "GET", path: executionPath(executionId, "/knowledge"),
          scope: "read", executionId: validateExecutionId(executionId),
          normalize: normalizeKnowledge,
        }, callOptions);
      },
      getLearning: function (executionId, callOptions) {
        return request({
          method: "GET", path: executionPath(executionId, "/learning"),
          scope: "read", executionId: validateExecutionId(executionId),
          normalize: normalizeLearning,
        }, callOptions);
      },
      getEvolution: function (executionId, callOptions) {
        return request({
          method: "GET", path: executionPath(executionId, "/evolution"),
          scope: "read", executionId: validateExecutionId(executionId),
          normalize: normalizeEvolution,
        }, callOptions);
      },
      getSystemStatus: function (callOptions) {
        return request({
          method: "GET", path: ENDPOINTS.systemStatus.path,
          absoluteUrl: config.healthUrl, scope: "public",
          normalize: normalizeSystemStatus,
        }, callOptions);
      },
    };
    // Promise API: synchronous validation failures reject, never throw
    // past a caller's .catch chain.
    ["ask", "getExecutions", "getExecution", "getExecutionTrace",
     "getCognitiveState", "getMemory", "getKnowledge", "getLearning",
     "getEvolution", "getSystemStatus"].forEach(function (name) {
      var original = client[name];
      client[name] = function () {
        try {
          return original.apply(null, arguments);
        } catch (error) {
          return Promise.reject(error);
        }
      };
    });
    return Object.freeze(client);
  }

  return Object.freeze({
    ApiClientError: ApiClientError,
    DEFAULT_CONFIG: DEFAULT_CONFIG,
    ENDPOINTS: ENDPOINTS,
    ERROR_KINDS: ERROR_KINDS,
    EXECUTION_STATUSES: EXECUTION_STATUSES,
    COGNITIVE_STAGES: COGNITIVE_STAGES,
    createApiClient: createApiClient,
    createFetchTransport: createFetchTransport,
    validateConfig: validateConfig,
    buildUrl: buildUrl,
    mapHttpError: mapHttpError,
    models: Object.freeze({
      normalizeExecution: normalizeExecution,
      normalizeExecutionList: normalizeExecutionList,
      normalizeTrace: normalizeTrace,
      normalizeCognitiveState: normalizeCognitiveState,
      normalizeMemory: normalizeMemory,
      normalizeKnowledge: normalizeKnowledge,
      normalizeLearning: normalizeLearning,
      normalizeEvolution: normalizeEvolution,
      normalizeSystemStatus: normalizeSystemStatus,
    }),
  });
});
