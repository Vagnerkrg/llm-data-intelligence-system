/* Cognitive Trace Visualization — issue #107.
 *
 * Vanilla, dependency-free state layer over the Application Shell
 * (#102), API Client Layer (#103), Authentication & Authorization UI
 * (#104), Query Interface (#105) and Execution Dashboard (#106).
 * It consumes only getExecutionTrace() from the API client
 * (GET /executions/{id}/trace, Observability Contract).
 *
 * The backend is the source of truth: events are kept in the exact
 * order returned, never reconstructed, re-sorted or given invented
 * causality/timestamps/durations. Stage grouping is presentation
 * only and preserves backend order inside each group. Metadata is
 * sanitized (secret-like keys/values dropped) and backend error
 * messages are never copied into the UI model.
 *
 * Incremental update = bounded, non-overlapping polling while the
 * backend declares a non-terminal execution status, replacing the
 * snapshot with the newest backend response while preserving the
 * user's selection/expansion when the event still exists.
 */
"use strict";

(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.LlmTrace = api;
  }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY_PATTERN =
    /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var SECRET_VALUE_PATTERN =
    /(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|bearer\s+\S{12,})/i;

  var DEFAULT_POLL_INTERVAL_MS = 3000;
  var MIN_POLL_INTERVAL_MS = 1000;
  var MAX_POLL_INTERVAL_MS = 60000;
  var DEFAULT_MAX_POLL_ATTEMPTS = 40;
  var MAX_POLL_ATTEMPTS = 300;
  var DEFAULT_MAX_EVENTS = 500;
  var MIN_MAX_EVENTS = 10;
  var MAX_MAX_EVENTS = 5000;

  var EXECUTION_STATUSES = Object.freeze([
    "created", "pending", "queued", "running", "completed",
    "failed", "timeout", "cancelled",
  ]);
  var NON_TERMINAL_STATUSES = Object.freeze([
    "created", "pending", "queued", "running",
  ]);
  var TERMINAL_STATUSES = Object.freeze([
    "completed", "failed", "timeout", "cancelled",
  ]);

  /* Canonical cognitive stages from the issue, in contract order:
     Reasoning -> Planning -> Execution -> Evaluation -> Learning
     -> Evolution. Memory/knowledge/tool/governance/security are
     event categories shown when the backend declares them. */
  var TRACE_STAGES = Object.freeze([
    { id: "reasoning", label: "Raciocínio" },
    { id: "planning", label: "Planejamento" },
    { id: "execution", label: "Execução" },
    { id: "evaluation", label: "Avaliação" },
    { id: "learning", label: "Aprendizado" },
    { id: "evolution", label: "Evolução" },
  ]);
  var EVENT_CATEGORIES = Object.freeze([
    { id: "tool", label: "Chamadas de ferramenta" },
    { id: "memory", label: "Eventos de memória" },
    { id: "knowledge", label: "Eventos de conhecimento" },
    { id: "governance", label: "Eventos de governança" },
    { id: "security", label: "Eventos de segurança" },
    { id: "other", label: "Outros eventos" },
  ]);

  var EVENT_STATE_VIEWS = Object.freeze({
    done: { label: "concluído", mark: "✓", tone: "success" },
    active: { label: "em execução", mark: "●", tone: "active" },
    pending: { label: "aguardando", mark: "○", tone: "neutral" },
    failed: { label: "com erro", mark: "✕", tone: "error" },
    skipped: { label: "ignorado", mark: "–", tone: "neutral" },
    unknown: { label: "estado desconhecido", mark: "?", tone: "warning" },
  });

  var ERROR_MESSAGES = Object.freeze({
    authentication:
      "Sua sessão não está autenticada ou expirou. Entre novamente.",
    authorization:
      "Você não tem permissão para ver o trace desta execução.",
    not_found: "Execução não encontrada.",
    timeout:
      "O carregamento do trace demorou demais. " +
      "Tente atualizar manualmente.",
    unavailable:
      "O trace está temporariamente indisponível. " +
      "Tente novamente em alguns instantes.",
    network:
      "Não foi possível comunicar com o serviço de trace. " +
      "Verifique a conexão e tente novamente.",
    cancelled: "O carregamento do trace foi interrompido.",
    contract:
      "A resposta do serviço veio em formato inesperado. " +
      "Tente novamente; se persistir, avise o suporte.",
    server:
      "Ocorreu um erro interno ao carregar o trace. " +
      "Tente novamente; se persistir, avise o suporte.",
    unexpected:
      "Algo deu errado ao carregar o trace. Tente novamente.",
  });

  function validateConfig(raw) {
    raw = raw || {};
    if (typeof raw !== "object" || Array.isArray(raw)) {
      throw new Error("configuração inválida");
    }
    Object.keys(raw).forEach(function (key) {
      if (SECRET_KEY_PATTERN.test(key)) {
        throw new Error(
          "configuração do frontend não pode conter segredos");
      }
    });
    var interval = Number.isInteger(raw.tracePollIntervalMs) &&
      raw.tracePollIntervalMs >= MIN_POLL_INTERVAL_MS &&
      raw.tracePollIntervalMs <= MAX_POLL_INTERVAL_MS
      ? raw.tracePollIntervalMs : DEFAULT_POLL_INTERVAL_MS;
    var maxAttempts =
      Number.isInteger(raw.tracePollMaxAttempts) &&
      raw.tracePollMaxAttempts >= 0 &&
      raw.tracePollMaxAttempts <= MAX_POLL_ATTEMPTS
        ? raw.tracePollMaxAttempts : DEFAULT_MAX_POLL_ATTEMPTS;
    var maxEvents = Number.isInteger(raw.traceMaxEvents) &&
      raw.traceMaxEvents >= MIN_MAX_EVENTS &&
      raw.traceMaxEvents <= MAX_MAX_EVENTS
      ? raw.traceMaxEvents : DEFAULT_MAX_EVENTS;
    return Object.freeze({
      pollIntervalMs: interval,
      maxPollAttempts: maxAttempts,
      maxEvents: maxEvents,
    });
  }

  function safeId(value) {
    if (typeof value !== "string") { return null; }
    var trimmed = value.trim();
    if (!trimmed || trimmed.length > 200 ||
        /[\s<>"']/.test(trimmed)) {
      return null;
    }
    return trimmed;
  }

  function safeText(value, maxLength) {
    if (typeof value !== "string") { return null; }
    var text = value.trim();
    if (!text || SECRET_VALUE_PATTERN.test(text)) { return null; }
    return text.slice(0, maxLength || 500);
  }

  function safeCode(value) {
    if (typeof value !== "string") { return null; }
    var code = value.trim();
    return /^[A-Za-z0-9_.:-]{1,80}$/.test(code) ? code : null;
  }

  function isTerminalStatus(status) {
    return TERMINAL_STATUSES.indexOf(status) >= 0;
  }

  function isNonTerminalStatus(status) {
    return NON_TERMINAL_STATUSES.indexOf(status) >= 0;
  }

  function normalizeStageId(value) {
    if (typeof value !== "string") { return null; }
    var stage = value.trim().toLowerCase().replace(/[\s-]+/g, "_");
    var aliases = {
      reason: "reasoning", reasoning: "reasoning",
      plan: "planning", planning: "planning",
      execute: "execution", execution: "execution",
      evaluate: "evaluation", evaluation: "evaluation",
      learn: "learning", learning: "learning",
      evolve: "evolution", evolution: "evolution",
      adaptation: "evolution",
    };
    return aliases[stage] || null;
  }

  /* Category is read from declared stage/type/component text only;
     an unrecognized event stays "other", never reclassified by
     guessing backend internals. */
  function eventCategory(event) {
    var haystack = [event.stage, event.eventType, event.component]
      .filter(Boolean).join(" ").toLowerCase();
    if (/(tool|function_call)/.test(haystack)) { return "tool"; }
    if (/memory/.test(haystack)) { return "memory"; }
    if (/knowledge/.test(haystack)) { return "knowledge"; }
    if (/governance|policy/.test(haystack)) { return "governance"; }
    if (/security|auth/.test(haystack)) { return "security"; }
    return normalizeStageId(event.stage) ? "stage" : "other";
  }

  /* Event state comes from the declared status, or from an explicit
     lifecycle suffix in the declared event type. Anything else is
     honestly "unknown". */
  function eventState(event) {
    var status = typeof event.status === "string"
      ? event.status.trim().toLowerCase() : "";
    if (["completed", "complete", "succeeded", "success", "done"]
        .indexOf(status) >= 0) { return "done"; }
    if (["running", "active", "in_progress", "in-progress",
         "processing", "started"].indexOf(status) >= 0) {
      return "active";
    }
    if (["pending", "created", "queued", "waiting", "not_started"]
        .indexOf(status) >= 0) { return "pending"; }
    if (["failed", "failure", "error", "timeout", "cancelled"]
        .indexOf(status) >= 0) { return "failed"; }
    if (["skipped", "skip", "not_applicable"].indexOf(status) >= 0) {
      return "skipped";
    }
    var type = typeof event.eventType === "string"
      ? event.eventType.trim().toLowerCase() : "";
    if (/(^|[._-])(completed|complete|succeeded|success|finished)$/
        .test(type)) { return "done"; }
    if (/(^|[._-])(started|begin|running)$/.test(type)) {
      return "active";
    }
    if (/(^|[._-])(failed|failure|error)$/.test(type)) {
      return "failed";
    }
    if (/(^|[._-])(skipped|skip)$/.test(type)) { return "skipped"; }
    return "unknown";
  }

  function formatTimestamp(value, locale) {
    if (typeof value !== "string" || !value.trim()) { return null; }
    var date = new Date(value);
    if (Number.isNaN(date.getTime())) { return null; }
    try {
      return new Intl.DateTimeFormat(locale || "pt-BR", {
        dateStyle: "short",
        timeStyle: "medium",
      }).format(date);
    } catch (error) {
      return date.toISOString();
    }
  }

  function formatDuration(durationMs) {
    if (!Number.isFinite(durationMs) || durationMs < 0) { return null; }
    if (durationMs < 1000) {
      return Math.round(durationMs) + " ms";
    }
    var seconds = durationMs / 1000;
    if (seconds < 60) {
      return seconds.toFixed(seconds < 10 ? 2 : 1)
        .replace(".", ",") + " s";
    }
    var minutes = Math.floor(seconds / 60);
    var rest = Math.round(seconds % 60);
    if (rest === 60) { minutes += 1; rest = 0; }
    return minutes + " min " + String(rest).padStart(2, "0") + " s";
  }

  /* Sanitized metadata entries: secret-like keys are dropped,
     secret-like values never become entries, depth/size bounded. */
  function metadataEntries(metadata, limit) {
    var entries = [];
    var max = Number.isInteger(limit) && limit > 0 ? limit : 24;

    function visit(value, path, depth) {
      if (entries.length >= max || depth > 3) { return; }
      if (value === null || value === undefined) {
        if (path) {
          entries.push({ key: path, value: "não informado" });
        }
        return;
      }
      if (typeof value === "string") {
        var text = safeText(value, 500);
        if (text && path) {
          entries.push({ key: path, value: text });
        }
        return;
      }
      if ((typeof value === "number" && Number.isFinite(value)) ||
          typeof value === "boolean") {
        entries.push({ key: path, value: String(value) });
        return;
      }
      if (Array.isArray(value)) {
        if (!value.length) {
          entries.push({ key: path, value: "lista vazia" });
          return;
        }
        value.slice(0, 8).forEach(function (item, index) {
          visit(item, path + "[" + index + "]", depth + 1);
        });
        return;
      }
      if (typeof value === "object") {
        Object.keys(value).sort().forEach(function (key) {
          if (SECRET_KEY_PATTERN.test(key)) { return; }
          visit(value[key], path ? path + "." + key : key, depth + 1);
        });
      }
    }

    if (metadata && typeof metadata === "object" &&
        !Array.isArray(metadata)) {
      visit(metadata, "", 0);
    }
    return entries.slice(0, max);
  }

  function declaredDurationMs(metadata) {
    if (!metadata || typeof metadata !== "object") { return null; }
    var value = metadata.duration_ms;
    if (!Number.isFinite(value)) { value = metadata.durationMs; }
    return Number.isFinite(value) && value >= 0 ? value : null;
  }

  function normalizeEvent(raw, index, executionId) {
    var event = raw && typeof raw === "object" && !Array.isArray(raw)
      ? raw : {};
    var metadata = event.metadata &&
      typeof event.metadata === "object" &&
      !Array.isArray(event.metadata) ? event.metadata : {};
    var normalized = {
      /* Consistent identification: backend event_id when declared,
         otherwise the backend-order position (never a fake id). */
      key: safeId(event.eventId) || ("event-" + (index + 1)),
      eventId: safeId(event.eventId),
      sequence: index + 1,
      executionId: safeId(event.executionId) || executionId,
      eventType: safeCode(event.eventType),
      timestamp: safeText(event.timestamp, 80),
      component: safeText(event.component, 120),
      stage: safeText(event.stage, 80),
      status: safeText(event.status, 40),
      metadata: metadata,
    };
    normalized.stageId = normalizeStageId(normalized.stage) ||
      normalizeStageId(normalized.eventType);
    normalized.category = eventCategory(normalized);
    normalized.state = eventState(normalized);
    var view = EVENT_STATE_VIEWS[normalized.state];
    normalized.stateLabel = view.label;
    normalized.mark = view.mark;
    normalized.tone = view.tone;
    normalized.durationMs = declaredDurationMs(metadata);
    normalized.metadataEntries = metadataEntries(metadata);
    normalized.correlationId =
      safeId(metadata.correlation_id) || safeId(metadata.correlationId);
    return Object.freeze(normalized);
  }

  function normalizeError(raw, index, executionId) {
    var error = raw && typeof raw === "object" && !Array.isArray(raw)
      ? raw : {};
    var metadata = error.metadata &&
      typeof error.metadata === "object" &&
      !Array.isArray(error.metadata) ? error.metadata : {};
    return Object.freeze({
      key: safeId(error.errorId) || ("error-" + (index + 1)),
      errorId: safeId(error.errorId),
      executionId: safeId(error.executionId) || executionId,
      timestamp: safeText(error.timestamp, 80),
      component: safeText(error.component, 120),
      stage: safeText(error.stage, 80),
      stageId: normalizeStageId(error.stage),
      severity: safeCode(error.severity),
      errorType: safeCode(error.errorType),
      /* Backend message deliberately not copied. */
      message: "Erro registrado pelo backend nesta execução.",
      recoverable: error.recoverable === true,
      metadataEntries: metadataEntries(metadata),
    });
  }

  function normalizeMetric(raw) {
    var metric = raw && typeof raw === "object" &&
      !Array.isArray(raw) ? raw : {};
    return Object.freeze({
      name: safeCode(metric.name),
      value: Number.isFinite(metric.value) ? metric.value : null,
      unit: safeText(metric.unit, 40),
      timestamp: safeText(metric.timestamp, 80),
      component: safeText(metric.component, 120),
      type: safeCode(metric.type),
    });
  }

  function contractError(executionId) {
    return { kind: "contract", status: null,
             executionId: executionId || null };
  }

  function normalizeTraceModel(raw, requestedId, maxEvents) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      throw contractError(requestedId);
    }
    var executionId = safeId(raw.executionId);
    if (!executionId || executionId !== requestedId ||
        typeof raw.status !== "string" || !raw.status.trim()) {
      throw contractError(requestedId);
    }
    var rawEvents = Array.isArray(raw.events) ? raw.events : [];
    var limit = Number.isInteger(maxEvents) && maxEvents > 0
      ? maxEvents : DEFAULT_MAX_EVENTS;
    /* Backend order preserved exactly; only the rendered window is
       capped for very large traces, with truncation declared. */
    var events = rawEvents.slice(0, limit).map(function (event, i) {
      return normalizeEvent(event, i, executionId);
    });
    var errors = (Array.isArray(raw.errors) ? raw.errors : [])
      .map(function (error, i) {
        return normalizeError(error, i, executionId);
      });
    var metrics = (Array.isArray(raw.metrics) ? raw.metrics : [])
      .map(normalizeMetric)
      .filter(function (metric) { return metric.name; });
    var meta = raw.meta && typeof raw.meta === "object" ? raw.meta : {};
    return Object.freeze({
      executionId: executionId,
      status: raw.status.trim().toLowerCase(),
      startedAt: safeText(raw.startedAt, 80),
      finishedAt: safeText(raw.finishedAt, 80),
      durationMs: Number.isFinite(raw.durationMs) &&
        raw.durationMs >= 0 ? raw.durationMs : null,
      correlationId: safeId(raw.correlationId) ||
        safeId(meta.correlationId),
      events: events,
      totalEvents: rawEvents.length,
      truncated: rawEvents.length > events.length,
      errors: errors,
      metrics: metrics,
    });
  }

  /* Stage group status aggregates only its declared events. */
  function groupState(events) {
    if (!events.length) { return "pending"; }
    var states = events.map(function (event) { return event.state; });
    if (states.indexOf("failed") >= 0) { return "failed"; }
    if (states.indexOf("active") >= 0) { return "active"; }
    if (states.every(function (s) { return s === "skipped"; })) {
      return "skipped";
    }
    if (states.indexOf("done") >= 0) { return "done"; }
    if (states.indexOf("pending") >= 0) { return "pending"; }
    return "unknown";
  }

  /* Groups: canonical stages first (always present so the cycle
     Reasoning -> ... -> Evolution is visible), then declared
     categories that actually have events. Backend order is kept
     inside every group. */
  function groupEvents(events) {
    var groups = TRACE_STAGES.map(function (stage) {
      var stageEvents = events.filter(function (event) {
        return event.stageId === stage.id;
      });
      var state = groupState(stageEvents);
      var view = EVENT_STATE_VIEWS[state];
      return Object.freeze({
        id: stage.id,
        label: stage.label,
        kind: "stage",
        events: stageEvents,
        state: state,
        stateLabel: view.label,
        mark: view.mark,
        tone: view.tone,
      });
    });
    EVENT_CATEGORIES.forEach(function (category) {
      var categoryEvents = events.filter(function (event) {
        return !event.stageId && event.category === category.id;
      });
      if (!categoryEvents.length) { return; }
      var state = groupState(categoryEvents);
      var view = EVENT_STATE_VIEWS[state];
      groups.push(Object.freeze({
        id: category.id,
        label: category.label,
        kind: "category",
        events: categoryEvents,
        state: state,
        stateLabel: view.label,
        mark: view.mark,
        tone: view.tone,
      }));
    });
    /* Categorized events that also declare a stage stay in their
       stage group; category counts remain available separately. */
    return groups;
  }

  function categoryCounts(events) {
    var counts = {};
    EVENT_CATEGORIES.forEach(function (category) {
      counts[category.id] = events.filter(function (event) {
        return event.category === category.id;
      }).length;
    });
    return Object.freeze(counts);
  }

  function activeEvent(events) {
    var active = null;
    events.forEach(function (event) {
      if (event.state === "active") { active = event; }
    });
    return active;
  }

  function mapError(error) {
    var status = error && Number.isInteger(error.status)
      ? error.status : null;
    var kind = error && typeof error.kind === "string"
      ? error.kind : null;
    var key;
    if (kind === "cancelled") { key = "cancelled"; }
    else if (kind === "timeout" || status === 408 || status === 504) {
      key = "timeout";
    } else if (status === 401 || kind === "authentication") {
      key = "authentication";
    } else if (status === 403 || kind === "authorization") {
      key = "authorization";
    } else if (status === 404 || kind === "not_found") {
      key = "not_found";
    } else if (status === 502 || status === 503 ||
               kind === "infrastructure") {
      key = "unavailable";
    } else if (kind === "network") { key = "network"; }
    else if (kind === "contract") { key = "contract"; }
    else if (status !== null && status >= 500) { key = "server"; }
    else { key = "unexpected"; }
    return Object.freeze({
      key: key,
      status: status,
      message: ERROR_MESSAGES[key],
      correlationId: safeId(error && error.correlationId),
      executionId: safeId(error && error.executionId),
      retryable: ["timeout", "unavailable", "network", "server"]
        .indexOf(key) >= 0,
    });
  }

  function createTraceController(options) {
    options = options || {};
    var config = validateConfig(options.config || {});
    var apiClient = options.apiClient || null;
    var auth = options.auth || null;
    var onChange = typeof options.onChange === "function"
      ? options.onChange : function () {};
    var setTimer = typeof options.setTimeout === "function"
      ? options.setTimeout
      : (typeof setTimeout !== "undefined" ? setTimeout : null);
    var clearTimer = typeof options.clearTimeout === "function"
      ? options.clearTimeout
      : (typeof clearTimeout !== "undefined" ? clearTimeout : null);
    var AbortCtor = options.AbortController ||
      (typeof AbortController !== "undefined" ? AbortController : null);

    var state = {
      viewState: "idle",
      executionId: null,
      trace: null,
      error: null,
      busy: false,
      refreshing: false,
      selectedKey: null,
      expandedKeys: {},
      collapsedGroups: {},
      pollAttempts: 0,
      pollingActive: false,
      pollingExhausted: false,
      lastUpdatedAt: null,
    };
    var loadSeq = 0;
    var pollTimer = null;
    var abortController = null;
    var disposed = false;

    function canRead() {
      return !auth || typeof auth.hasScope !== "function" ||
        auth.hasScope("read");
    }

    function snapshot() {
      var trace = state.trace;
      var events = trace ? trace.events : [];
      var selected = null;
      events.forEach(function (event) {
        if (event.key === state.selectedKey) { selected = event; }
      });
      return Object.freeze({
        viewState: state.viewState,
        executionId: state.executionId,
        trace: trace,
        status: trace ? trace.status : null,
        terminal: trace ? isTerminalStatus(trace.status) : false,
        nonTerminal: trace ? isNonTerminalStatus(trace.status) : false,
        events: events,
        totalEvents: trace ? trace.totalEvents : 0,
        truncated: trace ? trace.truncated : false,
        groups: groupEvents(events),
        categoryCounts: categoryCounts(events),
        activeEvent: activeEvent(events),
        selectedEvent: selected,
        selectedKey: selected ? selected.key : null,
        expandedKeys: Object.assign({}, state.expandedKeys),
        collapsedGroups: Object.assign({}, state.collapsedGroups),
        errors: trace ? trace.errors : [],
        metrics: trace ? trace.metrics : [],
        correlationId: trace ? trace.correlationId : null,
        error: state.error,
        busy: state.busy,
        refreshing: state.refreshing,
        canRefresh: Boolean(state.executionId && !state.busy),
        polling: Object.freeze({
          active: state.pollingActive,
          attempts: state.pollAttempts,
          maxAttempts: config.maxPollAttempts,
          intervalMs: config.pollIntervalMs,
          exhausted: state.pollingExhausted,
        }),
        lastUpdatedAt: state.lastUpdatedAt,
        config: config,
      });
    }

    function emit() { onChange(snapshot()); }

    function clearPollTimer() {
      if (pollTimer !== null && clearTimer) {
        clearTimer(pollTimer);
      }
      pollTimer = null;
      state.pollingActive = false;
    }

    function viewStateForTrace(trace, partial) {
      if (!trace) { return "error"; }
      if (!trace.events.length && !trace.errors.length) {
        return "empty";
      }
      if (partial || trace.truncated || trace.errors.length) {
        return "partial";
      }
      if (EXECUTION_STATUSES.indexOf(trace.status) < 0) {
        return "unknown";
      }
      return "ready";
    }

    function schedulePoll() {
      clearPollTimer();
      if (disposed || !state.executionId || !state.trace ||
          !isNonTerminalStatus(state.trace.status) ||
          state.pollAttempts >= config.maxPollAttempts ||
          !setTimer) {
        state.pollingExhausted = Boolean(
          state.trace && isNonTerminalStatus(state.trace.status) &&
          state.pollAttempts >= config.maxPollAttempts);
        return;
      }
      state.pollingActive = true;
      pollTimer = setTimer(function () {
        pollTimer = null;
        state.pollingActive = false;
        state.pollAttempts += 1;
        load(state.executionId, { polling: true });
      }, config.pollIntervalMs);
    }

    function clearTrace() {
      state.trace = null;
      state.selectedKey = null;
      state.expandedKeys = {};
      state.collapsedGroups = {};
    }

    function fail(error, requestedId) {
      var mapped = mapError(error);
      var hasPrevious = Boolean(state.trace &&
        state.executionId === requestedId);
      state.error = mapped;
      state.busy = false;
      state.refreshing = false;
      if (mapped.key === "not_found") {
        state.viewState = "not_found";
        clearTrace();
        clearPollTimer();
      } else if (mapped.key === "authentication" ||
                 mapped.key === "authorization") {
        state.viewState = "error";
        clearTrace();
        clearPollTimer();
      } else if (hasPrevious) {
        /* Keep the last backend-declared trace, marked partial. */
        state.viewState = "partial";
        schedulePoll();
      } else if (mapped.key === "timeout" ||
                 mapped.key === "unavailable" ||
                 mapped.key === "network") {
        state.viewState = "unavailable";
        clearPollTimer();
      } else {
        state.viewState = "error";
        clearPollTimer();
      }
      emit();
      return snapshot();
    }

    function load(executionId, loadOptions) {
      loadOptions = loadOptions || {};
      var id = safeId(executionId);
      disposed = false;
      clearPollTimer();
      if (!id) {
        state.executionId = null;
        clearTrace();
        state.error = null;
        state.viewState = "idle";
        state.busy = false;
        state.refreshing = false;
        emit();
        return Promise.resolve(snapshot());
      }
      if (state.executionId !== id) {
        clearTrace();
        state.pollAttempts = 0;
        state.pollingExhausted = false;
        state.lastUpdatedAt = null;
      }
      if (loadOptions.manual) {
        state.pollAttempts = 0;
        state.pollingExhausted = false;
      }
      state.executionId = id;
      state.error = null;

      if (!canRead()) {
        return Promise.resolve(fail(
          { kind: "authorization", status: 403, executionId: id }, id));
      }
      if (!apiClient ||
          typeof apiClient.getExecutionTrace !== "function") {
        return Promise.resolve(fail(
          { kind: "infrastructure", status: 503, executionId: id }, id));
      }

      var seq = ++loadSeq;
      state.busy = true;
      state.refreshing = Boolean(state.trace);
      if (!state.trace) { state.viewState = "loading"; }
      emit();

      abortController = AbortCtor ? new AbortCtor() : null;
      var callOptions = abortController
        ? { signal: abortController.signal } : {};

      return Promise.resolve()
        .then(function () {
          return apiClient.getExecutionTrace(id, callOptions);
        })
        .then(function (rawTrace) {
          if (seq !== loadSeq || disposed) { return snapshot(); }
          var trace = normalizeTraceModel(rawTrace, id, config.maxEvents);
          state.trace = trace;
          /* Preserve selection/expansion across incremental updates
             only while the same event key still exists. */
          var keys = {};
          trace.events.forEach(function (event) { keys[event.key] = true; });
          if (state.selectedKey && !keys[state.selectedKey]) {
            state.selectedKey = null;
          }
          Object.keys(state.expandedKeys).forEach(function (key) {
            if (!keys[key]) { delete state.expandedKeys[key]; }
          });
          state.viewState = viewStateForTrace(trace, false);
          state.busy = false;
          state.refreshing = false;
          state.lastUpdatedAt = new Date().toISOString();
          schedulePoll();
          emit();
          return snapshot();
        })
        .catch(function (error) {
          if (seq !== loadSeq || disposed) { return snapshot(); }
          return fail(error, id);
        });
    }

    function refresh() {
      if (!state.executionId || state.busy) {
        return Promise.resolve(snapshot());
      }
      return load(state.executionId, { manual: true });
    }

    function select(key) {
      var exists = state.trace && state.trace.events.some(
        function (event) { return event.key === key; });
      state.selectedKey = exists ? key : null;
      if (exists) { state.expandedKeys[key] = true; }
      emit();
      return snapshot();
    }

    function toggleEvent(key) {
      var exists = state.trace && state.trace.events.some(
        function (event) { return event.key === key; });
      if (!exists) { return snapshot(); }
      if (state.expandedKeys[key]) {
        delete state.expandedKeys[key];
      } else {
        state.expandedKeys[key] = true;
      }
      emit();
      return snapshot();
    }

    function toggleGroup(groupId) {
      if (state.collapsedGroups[groupId]) {
        delete state.collapsedGroups[groupId];
      } else {
        state.collapsedGroups[groupId] = true;
      }
      emit();
      return snapshot();
    }

    function expandAll() {
      if (state.trace) {
        state.trace.events.forEach(function (event) {
          state.expandedKeys[event.key] = true;
        });
      }
      state.collapsedGroups = {};
      emit();
      return snapshot();
    }

    function collapseAll() {
      state.expandedKeys = {};
      emit();
      return snapshot();
    }

    function stop() {
      loadSeq += 1;
      clearPollTimer();
      if (abortController && typeof abortController.abort === "function") {
        abortController.abort();
      }
      abortController = null;
      state.busy = false;
      state.refreshing = false;
      emit();
      return snapshot();
    }

    function dispose() {
      disposed = true;
      return stop();
    }

    return Object.freeze({
      load: load,
      refresh: refresh,
      select: select,
      toggleEvent: toggleEvent,
      toggleGroup: toggleGroup,
      expandAll: expandAll,
      collapseAll: collapseAll,
      stop: stop,
      dispose: dispose,
      getState: snapshot,
    });
  }

  return Object.freeze({
    EXECUTION_STATUSES: EXECUTION_STATUSES,
    NON_TERMINAL_STATUSES: NON_TERMINAL_STATUSES,
    TERMINAL_STATUSES: TERMINAL_STATUSES,
    TRACE_STAGES: TRACE_STAGES,
    EVENT_CATEGORIES: EVENT_CATEGORIES,
    EVENT_STATE_VIEWS: EVENT_STATE_VIEWS,
    ERROR_MESSAGES: ERROR_MESSAGES,
    validateConfig: validateConfig,
    safeId: safeId,
    normalizeStageId: normalizeStageId,
    eventCategory: eventCategory,
    eventState: eventState,
    formatTimestamp: formatTimestamp,
    formatDuration: formatDuration,
    metadataEntries: metadataEntries,
    normalizeTraceModel: normalizeTraceModel,
    groupEvents: groupEvents,
    groupState: groupState,
    categoryCounts: categoryCounts,
    activeEvent: activeEvent,
    mapError: mapError,
    createTraceController: createTraceController,
  });
});
