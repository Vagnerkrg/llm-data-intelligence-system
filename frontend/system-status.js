/* UI Observability & System Status Dashboard — issue #114.
 * Vanilla state layer over shell #102, API Client #103, auth #104,
 * Execution Dashboard #106, Trace #107, Learning/Evolution #109 and
 * UI States #111. Consumes only apiClient.getSystemStatus().
 *
 * Honest contract note: the issue flow mentions a dedicated status
 * endpoint, but the published contract (#103) exposes
 * getSystemStatus() over
 * the existing public GET /health, returning status/app/version/
 * environment. This layer never calls an invented route and never
 * infers component health: components, metrics, incidents and
 * observability summaries render only when the backend declares them
 * in the model, and detailed sections additionally require the
 * backend-declared "read" scope (permission-aware metrics). Unknown
 * is never treated as healthy; unavailable is never empty.
 */
"use strict";
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) { root.LlmSystemStatus = api; }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY = /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie|hostname|host|internal|endpoint|url|address|ip)/i;
  var SECRET_VALUE = /(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|bearer\s+\S{12,})/gi;
  var ENVIRONMENTS = ["development", "testing", "staging", "production"];
  var COMPONENT_LABELS = Object.freeze({
    api: "API",
    agent_runtime: "Agent Runtime",
    cognitive_pipeline: "Cognitive Pipeline",
    memory: "Memory",
    knowledge: "Knowledge",
    learning: "Learning",
    evolution: "Evolution",
    database: "Database",
    external_dependencies: "External Dependencies",
    external_dependency: "External Dependencies",
    dependencies: "External Dependencies",
  });
  var STATUS_MAP = Object.freeze({
    operational: "operational", healthy: "operational",
    ok: "operational", up: "operational", available: "operational",
    degraded: "degraded", partial: "degraded",
    partially_available: "degraded", warning: "degraded",
    unavailable: "unavailable", down: "unavailable",
    failed: "unavailable", failure: "unavailable",
    error: "unavailable", unhealthy: "unavailable",
    maintenance: "maintenance", in_maintenance: "maintenance",
    unknown: "unknown",
  });
  var STATUS_PRESENTATION = Object.freeze({
    operational: Object.freeze({ label: "Operacional", mark: "✓", tone: "success" }),
    degraded: Object.freeze({ label: "Degradado", mark: "●", tone: "warning" }),
    unavailable: Object.freeze({ label: "Indisponível", mark: "✕", tone: "error" }),
    maintenance: Object.freeze({ label: "Em manutenção", mark: "◐", tone: "info" }),
    unknown: Object.freeze({ label: "Desconhecido", mark: "?", tone: "neutral" }),
  });
  var VIEW_STATES = Object.freeze(["idle", "loading", "ready",
    "partial", "unavailable", "error"]);
  var ERRORS = Object.freeze({
    authentication: "Sua sessão não está autenticada ou expirou. Entre novamente.",
    authorization: "Você não tem permissão para ver os detalhes de status.",
    not_found: "Status do sistema não encontrado.",
    rate_limit: "Muitas solicitações. Aguarde um instante e tente atualizar.",
    timeout: "A verificação demorou demais. Tente atualizar manualmente.",
    unavailable: "O status está temporariamente indisponível. Tente novamente em alguns instantes.",
    network: "Não foi possível comunicar com o serviço. Verifique a conexão e tente novamente.",
    cancelled: "A verificação foi interrompida.",
    contract: "A resposta do serviço veio em formato inesperado. Tente novamente; se persistir, avise o suporte.",
    server: "Ocorreu um erro interno ao verificar o status. Tente novamente; se persistir, avise o suporte.",
    unexpected: "Algo deu errado ao verificar o status. Tente novamente.",
  });

  function validateConfig(raw) {
    raw = raw || {};
    if (typeof raw !== "object" || Array.isArray(raw)) {
      throw new Error("configuração inválida");
    }
    Object.keys(raw).forEach(function (k) {
      if (/(secret|password|passwd|token|api[_-]?key|credential|private)/i.test(k)) {
        throw new Error("configuração do frontend não pode conter segredos");
      }
    });
    function bounded(v, min, max, d) {
      return Number.isInteger(v) && v >= min && v <= max ? v : d;
    }
    return Object.freeze({
      /* Automatic refresh is bounded: minimum 10s interval and a cap
         on attempts, so it never generates excessive load. */
      autoRefresh: raw.systemStatusAutoRefresh !== false,
      refreshIntervalMs: bounded(raw.systemStatusRefreshIntervalMs,
        10000, 300000, 30000),
      refreshMaxAttempts: bounded(raw.systemStatusRefreshMaxAttempts,
        0, 120, 20),
      detailMaxLength: bounded(raw.systemStatusDetailMaxLength,
        80, 2000, 500),
      maxComponents: bounded(raw.systemStatusMaxComponents, 1, 100, 50),
    });
  }

  function mapStatus(raw) {
    if (typeof raw !== "string") { return "unknown"; }
    var key = raw.trim().toLowerCase().replace(/[\s-]+/g, "_");
    return Object.prototype.hasOwnProperty.call(STATUS_MAP, key)
      ? STATUS_MAP[key] : "unknown";
  }
  function present(status) {
    var mapped = mapStatus(status);
    var p = STATUS_PRESENTATION[mapped];
    return Object.freeze({ status: mapped, label: p.label,
      mark: p.mark, tone: p.tone });
  }
  function sanitizeText(v, max) {
    if (typeof v !== "string") { return null; }
    var text = v.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, " ")
      .replace(SECRET_VALUE, "[conteúdo sensível omitido]")
      .replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
        "[e-mail omitido]")
      .replace(/\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b/g,
        "[endereço omitido]")
      .replace(/\b[a-z0-9-]+\.(?:internal|local|lan|corp|intranet)\b/gi,
        "[host interno omitido]")
      .replace(/https?:\/\/[^\s/@]+@[^\s]+/gi, "[endereço omitido]")
      .trim();
    if (!text) { return null; }
    var limit = max || 500;
    return text.slice(0, limit);
  }
  function safeNumber(v) {
    return typeof v === "number" && Number.isFinite(v) && v >= 0
      ? v : null;
  }
  function safeVersion(v) {
    if (typeof v !== "string") { return null; }
    var t = v.trim();
    return /^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$/.test(t) ? t : null;
  }
  function safeTimestamp(v) {
    if (typeof v !== "string") { return null; }
    var t = v.trim();
    return t.length <= 80 && !Number.isNaN(Date.parse(t)) ? t : null;
  }
  function declared(obj, keys) {
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
      return undefined;
    }
    for (var i = 0; i < keys.length; i++) {
      if (obj[keys[i]] !== undefined && obj[keys[i]] !== null) {
        return obj[keys[i]];
      }
    }
    return undefined;
  }
  function normalizeComponent(raw, config) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      return null;
    }
    var idRaw = declared(raw, ["id", "name", "component", "service"]);
    if (typeof idRaw !== "string") { return null; }
    var id = idRaw.trim().toLowerCase().replace(/[\s-]+/g, "_");
    if (!/^[a-z][a-z0-9_]{0,63}$/.test(id)) { return null; }
    var label = COMPONENT_LABELS[id] ||
      sanitizeText(declared(raw, ["label", "display_name"]), 80) || id;
    var status = present(declared(raw, ["status", "health", "state"]));
    return Object.freeze({
      id: id,
      label: label,
      status: status.status,
      statusLabel: status.label,
      mark: status.mark,
      tone: status.tone,
      detail: sanitizeText(
        declared(raw, ["detail", "details", "message", "summary"]),
        config.detailMaxLength),
      lastCheckedAt: safeTimestamp(declared(raw,
        ["last_checked_at", "lastCheckedAt", "checked_at", "checkedAt"])),
      latencyMs: safeNumber(declared(raw,
        ["latency_ms", "latencyMs", "api_latency_ms"])),
      availability: safeNumber(declared(raw,
        ["availability", "availability_percent", "availabilityPercent"])),
    });
  }
  function normalizeComponents(raw, config) {
    var list = null;
    if (Array.isArray(raw)) { list = raw; }
    else if (raw && typeof raw === "object") {
      list = Object.keys(raw).map(function (key) {
        var value = raw[key];
        if (typeof value === "string") {
          return { id: key, status: value };
        }
        if (value && typeof value === "object" && !Array.isArray(value)) {
          return Object.assign({ id: key }, value);
        }
        return null;
      });
    }
    if (!list) { return null; }
    var items = list.map(function (item) {
      return normalizeComponent(item, config);
    }).filter(Boolean);
    return Object.freeze({
      items: Object.freeze(items.slice(0, config.maxComponents)),
      truncated: items.length > config.maxComponents,
      total: items.length,
    });
  }
  function normalizeMetrics(raw) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      return null;
    }
    var metrics = {
      apiLatencyMs: safeNumber(declared(raw,
        ["api_latency_ms", "apiLatencyMs", "latency_ms", "latencyMs"])),
      uptimeSeconds: safeNumber(declared(raw,
        ["uptime_seconds", "uptimeSeconds", "uptime"])),
      activeExecutions: safeNumber(declared(raw,
        ["active_executions", "activeExecutions"])),
      recentFailures: safeNumber(declared(raw,
        ["recent_failures", "recentFailures", "failures"])),
      totalExecutions: safeNumber(declared(raw,
        ["total_executions", "totalExecutions", "executions"])),
      availability: safeNumber(declared(raw,
        ["availability", "availability_percent", "availabilityPercent"])),
    };
    var any = Object.keys(metrics).some(function (k) {
      return metrics[k] !== null;
    });
    return any ? Object.freeze(metrics) : null;
  }
  function normalizeIncidents(raw, config) {
    if (!Array.isArray(raw)) { return null; }
    var items = raw.map(function (item) {
      if (!item || typeof item !== "object" || Array.isArray(item)) {
        return null;
      }
      var title = sanitizeText(declared(item,
        ["title", "summary", "message"]), config.detailMaxLength);
      if (!title) { return null; }
      var status = present(declared(item, ["status", "state"]));
      return Object.freeze({
        title: title,
        status: status.status,
        statusLabel: status.label,
        startedAt: safeTimestamp(declared(item,
          ["started_at", "startedAt", "created_at", "createdAt"])),
      });
    }).filter(Boolean);
    return items.length ? Object.freeze(items.slice(0, 20)) : null;
  }
  function normalizeObservability(raw, config) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      return null;
    }
    var rows = [];
    Object.keys(raw).slice(0, 30).forEach(function (key) {
      if (SECRET_KEY.test(key)) { return; }
      var value = raw[key];
      var rendered = null;
      if (typeof value === "number" && Number.isFinite(value)) {
        rendered = String(value);
      } else if (typeof value === "boolean") {
        rendered = value ? "sim" : "não";
      } else if (typeof value === "string") {
        rendered = sanitizeText(value, config.detailMaxLength);
      }
      if (rendered !== null) {
        rows.push(Object.freeze({ key: key, value: rendered }));
      }
    });
    return rows.length ? Object.freeze(rows) : null;
  }
  function normalizeModel(raw, config, canViewDetails) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      throw { kind: "contract", status: null };
    }
    if (typeof raw.status !== "string" || !raw.status.trim()) {
      throw { kind: "contract", status: null };
    }
    var overall = present(raw.status);
    var environment = typeof raw.environment === "string" &&
      ENVIRONMENTS.indexOf(raw.environment.toLowerCase()) >= 0
      ? raw.environment.toLowerCase() : null;
    var model = {
      overall: overall,
      declaredStatus: sanitizeText(raw.status, 80),
      app: sanitizeText(raw.app, 120),
      version: safeVersion(raw.version),
      environment: environment,
      lastCheckedAt: safeTimestamp(declared(raw,
        ["last_checked_at", "lastCheckedAt", "checked_at",
         "checkedAt", "timestamp"])),
      detailsVisible: Boolean(canViewDetails),
      components: null,
      metrics: null,
      incidents: null,
      observability: null,
      partial: raw.partial === true,
    };
    if (canViewDetails) {
      model.components = normalizeComponents(
        declared(raw, ["components", "services", "component_status"]),
        config);
      model.metrics = normalizeMetrics(
        declared(raw, ["metrics", "runtime_metrics", "execution_metrics"]) ||
        raw);
      model.incidents = normalizeIncidents(
        declared(raw, ["incidents", "active_incidents"]), config);
      model.observability = normalizeObservability(
        declared(raw, ["observability", "observability_summary"]), config);
    }
    return Object.freeze(model);
  }
  function errorInfo(error) {
    var kind = error && typeof error.kind === "string"
      ? error.kind : null;
    var status = error && Number.isInteger(error.status)
      ? error.status : null;
    var code = error && typeof error.code === "string"
      ? error.code : null;
    var key = "unexpected";
    if (status === 401 || kind === "authentication") {
      key = "authentication";
    } else if (status === 403 || kind === "authorization") {
      key = "authorization";
    } else if (status === 404 || kind === "not_found") {
      key = "not_found";
    } else if (status === 429 || kind === "rate_limit") {
      key = "rate_limit";
    } else if (kind === "timeout") { key = "timeout"; }
    else if (kind === "cancelled") { key = "cancelled"; }
    else if (kind === "contract") { key = "contract"; }
    else if (kind === "network") { key = "network"; }
    else if (kind === "infrastructure" || status === 502 ||
             status === 503) { key = "unavailable"; }
    else if (status !== null && status >= 500) { key = "server"; }
    return Object.freeze({
      key: key,
      message: ERRORS[key],
      status: status,
      code: code && /^[A-Z0-9_.-]{1,80}$/.test(code) ? code : null,
      correlationId: error && typeof error.correlationId === "string" &&
        error.correlationId.length <= 200 &&
        !/[\s<>"']/.test(error.correlationId)
        ? error.correlationId : null,
    });
  }

  function createSystemStatusController(options) {
    options = options || {};
    var config = validateConfig(options.config || {});
    var apiClient = options.apiClient || null;
    var auth = options.auth || null;
    var onChange = typeof options.onChange === "function"
      ? options.onChange : function () {};
    var now = typeof options.now === "function"
      ? options.now : function () { return new Date(); };
    var setTimer = typeof options.setTimeout === "function"
      ? options.setTimeout : setTimeout;
    var clearTimer = typeof options.clearTimeout === "function"
      ? options.clearTimeout : clearTimeout;
    var timer = null;
    var generation = 0;
    var state = {
      viewState: "idle",
      model: null,
      error: null,
      refreshing: false,
      lastCheckedAt: null,
      autoRefreshAttempts: 0,
      autoRefreshActive: false,
    };
    function snapshot() {
      return Object.freeze(Object.assign({}, state));
    }
    function emit() { onChange(snapshot()); }
    function canViewDetails() {
      return Boolean(auth && typeof auth.hasScope === "function" &&
        auth.hasScope("read"));
    }
    function stopAutoRefresh() {
      if (timer !== null) { clearTimer(timer); timer = null; }
      if (state.autoRefreshActive) {
        state.autoRefreshActive = false;
        emit();
      }
    }
    function scheduleAutoRefresh() {
      if (!config.autoRefresh || config.refreshMaxAttempts === 0 ||
          state.autoRefreshAttempts >= config.refreshMaxAttempts) {
        state.autoRefreshActive = false;
        return;
      }
      state.autoRefreshActive = true;
      timer = setTimer(function () {
        timer = null;
        state.autoRefreshAttempts += 1;
        load({ automatic: true });
      }, config.refreshIntervalMs);
    }
    function load(loadOptions) {
      loadOptions = loadOptions || {};
      if (!loadOptions.automatic) {
        state.autoRefreshAttempts = 0;
        if (timer !== null) { clearTimer(timer); timer = null; }
      }
      var gen = ++generation;
      var hadModel = Boolean(state.model);
      state.refreshing = true;
      if (!hadModel) { state.viewState = "loading"; }
      state.error = null;
      emit();
      if (!apiClient ||
          typeof apiClient.getSystemStatus !== "function") {
        state.refreshing = false;
        state.viewState = hadModel ? "partial" : "unavailable";
        state.error = errorInfo({ kind: "infrastructure" });
        emit();
        return Promise.resolve(snapshot());
      }
      return Promise.resolve()
        .then(function () { return apiClient.getSystemStatus(); })
        .then(function (raw) {
          if (gen !== generation) { return snapshot(); }
          var model = normalizeModel(raw, config, canViewDetails());
          state.model = model;
          state.lastCheckedAt = model.lastCheckedAt ||
            now().toISOString();
          state.viewState = model.partial ? "partial" : "ready";
          state.error = null;
          state.refreshing = false;
          scheduleAutoRefresh();
          emit();
          return snapshot();
        })
        .catch(function (error) {
          if (gen !== generation) { return snapshot(); }
          var info = errorInfo(error);
          state.refreshing = false;
          state.error = info;
          if (info.key === "authentication" ||
              info.key === "authorization") {
            /* 401/403 never keep operational details on screen. */
            state.model = null;
            state.lastCheckedAt = null;
            state.viewState = "error";
            stopAutoRefresh();
          } else if (hadModel) {
            /* Partial: previous declared data stays, clearly stale. */
            state.viewState = "partial";
            scheduleAutoRefresh();
          } else {
            state.viewState = info.key === "unavailable" ||
              info.key === "network" ? "unavailable" : "error";
            scheduleAutoRefresh();
          }
          emit();
          return snapshot();
        });
    }
    return Object.freeze({
      config: config,
      getState: snapshot,
      load: load,
      refresh: function () { return load({}); },
      stop: function () {
        generation += 1;
        state.refreshing = false;
        stopAutoRefresh();
      },
    });
  }

  return Object.freeze({
    COMPONENT_LABELS: COMPONENT_LABELS,
    STATUS_PRESENTATION: STATUS_PRESENTATION,
    VIEW_STATES: VIEW_STATES,
    validateConfig: validateConfig,
    mapStatus: mapStatus,
    present: present,
    sanitizeText: sanitizeText,
    normalizeModel: normalizeModel,
    errorInfo: errorInfo,
    createSystemStatusController: createSystemStatusController,
  });
});
