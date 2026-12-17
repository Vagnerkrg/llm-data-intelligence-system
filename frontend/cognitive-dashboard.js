/* Cognitive Dashboard — issue #116.
 *
 * Consolidated, read-only view of one execution: execution summary,
 * cognitive pipeline/state, final answer, trace/memory/knowledge/
 * learning/evolution summaries, declared performance and system
 * status. It consumes only public models from the API Client (#103)
 * and reflects read authorization from #104. Detailed views keep
 * ownership of their data (#106-#110, #114); this layer duplicates
 * no backend logic, infers no state, calls no fetch directly and
 * renders summaries only from declared fields. A failing secondary
 * section yields a partial dashboard; 401/403 clear all data.
 * Automatic updates are bounded polling while the backend declares
 * a non-terminal execution status.
 */
"use strict";

(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) { root.LlmCognitiveDashboard = api; }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY_PATTERN =
    /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var SECRET_VALUE_PATTERN =
    /(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})/;

  var STAGES = Object.freeze([
    { id: "reasoning", label: "Raciocínio" },
    { id: "planning", label: "Planejamento" },
    { id: "execution", label: "Execução" },
    { id: "memory", label: "Memória" },
    { id: "knowledge", label: "Conhecimento" },
    { id: "evaluation", label: "Avaliação" },
    { id: "learning", label: "Aprendizado" },
    { id: "evolution", label: "Evolução" },
    { id: "adaptation", label: "Adaptação" },
  ]);
  var NON_TERMINAL = ["created", "pending", "queued", "running"];
  var TERMINAL = ["completed", "failed", "timeout", "cancelled"];
  var STATUS_VIEWS = Object.freeze({
    created: { label: "Criada", mark: "○", tone: "neutral" },
    pending: { label: "Aguardando execução", mark: "○", tone: "neutral" },
    queued: { label: "Na fila", mark: "○", tone: "neutral" },
    running: { label: "Em execução", mark: "●", tone: "active" },
    completed: { label: "Concluída", mark: "✓", tone: "success" },
    failed: { label: "Falhou", mark: "✕", tone: "error" },
    timeout: { label: "Tempo limite excedido", mark: "◷", tone: "warning" },
    cancelled: { label: "Cancelada", mark: "■", tone: "warning" },
    unknown: { label: "Estado desconhecido", mark: "?", tone: "warning" },
  });
  var STAGE_VIEWS = Object.freeze({
    done: { label: "concluído", mark: "✓" },
    active: { label: "em andamento", mark: "●" },
    pending: { label: "aguardando", mark: "○" },
    failed: { label: "falhou", mark: "✕" },
    skipped: { label: "ignorado", mark: "–" },
    unknown: { label: "estado desconhecido", mark: "?" },
  });
  var ERROR_MESSAGES = Object.freeze({
    authentication: "Sua sessão não está autenticada ou expirou. Entre novamente.",
    authorization: "Você não tem permissão para ver este dashboard cognitivo.",
    not_found: "Execução não encontrada.",
    timeout: "O carregamento do dashboard demorou demais. Tente atualizar.",
    unavailable: "O dashboard cognitivo está temporariamente indisponível.",
    network: "Não foi possível comunicar com o serviço. Verifique a conexão.",
    contract: "A resposta do serviço veio em formato inesperado.",
    server: "Ocorreu um erro interno ao carregar o dashboard.",
    cancelled: "O carregamento foi interrompido.",
    unexpected: "Algo deu errado ao carregar o dashboard. Tente novamente.",
  });
  var SECTIONS = Object.freeze([
    "execution", "cognitive", "trace", "memory", "knowledge",
    "learning", "evolution", "systemStatus",
  ]);

  function validateConfig(raw) {
    raw = raw || {};
    if (typeof raw !== "object" || Array.isArray(raw)) {
      throw new Error("configuração inválida");
    }
    Object.keys(raw).forEach(function (key) {
      if (SECRET_KEY_PATTERN.test(key)) {
        throw new Error("configuração do frontend não pode conter segredos");
      }
    });
    function bounded(value, min, max, fallback) {
      return Number.isInteger(value) && value >= min && value <= max
        ? value : fallback;
    }
    return Object.freeze({
      pollIntervalMs: bounded(raw.cognitivePollIntervalMs, 1000, 60000, 3000),
      maxPollAttempts: bounded(raw.cognitivePollMaxAttempts, 0, 300, 40),
      answerMaxLength: bounded(raw.cognitiveAnswerMaxLength, 200, 50000, 20000),
      summaryMaxLength: bounded(raw.cognitiveSummaryMaxLength, 80, 2000, 500),
      maxTransitions: bounded(raw.cognitiveMaxTransitions, 1, 200, 50),
      maxMetrics: bounded(raw.cognitiveMaxMetrics, 1, 100, 24),
    });
  }

  function safeId(value) {
    if (typeof value !== "string") { return null; }
    var trimmed = value.trim();
    return trimmed && trimmed.length <= 200 && !/[\s<>"']/.test(trimmed)
      ? trimmed : null;
  }
  function safeText(value, maxLength) {
    if (typeof value !== "string") { return null; }
    var text = value.trim();
    if (!text || SECRET_VALUE_PATTERN.test(text)) { return null; }
    return text.slice(0, maxLength || 500);
  }
  function safeCode(value) {
    return typeof value === "string" &&
      /^[A-Za-z0-9_.:-]{1,80}$/.test(value.trim())
      ? value.trim() : null;
  }
  function count(value, fallback) {
    return Number.isInteger(value) && value >= 0 ? value : fallback;
  }
  function stageState(rawStatus) {
    var status = typeof rawStatus === "string"
      ? rawStatus.trim().toLowerCase() : "";
    if (["completed", "complete", "succeeded", "success", "done"]
        .indexOf(status) >= 0) { return "done"; }
    if (["running", "active", "in_progress", "in-progress", "processing"]
        .indexOf(status) >= 0) { return "active"; }
    if (["not_started", "not-started", "pending", "created", "queued",
         "waiting"].indexOf(status) >= 0) { return "pending"; }
    if (["failed", "failure", "error", "timeout", "cancelled"]
        .indexOf(status) >= 0) { return "failed"; }
    if (["skipped", "skip", "not_applicable"].indexOf(status) >= 0) {
      return "skipped";
    }
    return "unknown";
  }
  function statusView(status) {
    var known = Object.prototype.hasOwnProperty.call(STATUS_VIEWS, status);
    var view = STATUS_VIEWS[known ? status : "unknown"];
    return Object.freeze({
      status: known ? status : "unknown",
      label: view.label, mark: view.mark, tone: view.tone,
      terminal: TERMINAL.indexOf(status) >= 0,
      nonTerminal: NON_TERMINAL.indexOf(status) >= 0,
    });
  }
  function stageViews(cognitive) {
    if (!cognitive || !cognitive.stages ||
        typeof cognitive.stages !== "object") { return []; }
    return STAGES.map(function (stage) {
      var raw = cognitive.stages[stage.id] || {};
      var state = stageState(raw.status);
      return Object.freeze({
        id: stage.id, label: stage.label, state: state,
        stateLabel: STAGE_VIEWS[state].label,
        mark: STAGE_VIEWS[state].mark,
        startedAt: safeText(raw.startedAt, 80),
        completedAt: safeText(raw.completedAt, 80),
        durationMs: Number.isFinite(raw.durationMs) && raw.durationMs >= 0
          ? raw.durationMs : null,
      });
    });
  }
  function progressFromStages(stages) {
    if (!stages.length) { return null; }
    var completed = stages.filter(function (s) {
      return s.state === "done";
    }).length;
    return Object.freeze({
      completed: completed, total: stages.length,
      percent: Math.round((completed / stages.length) * 100),
      label: completed + " de " + stages.length +
        " etapas cognitivas concluídas",
    });
  }
  function lifecycleState(status) {
    var finalLabel = status === "completed" ? "Concluída"
      : status === "failed" ? "Falhou"
      : status === "timeout" ? "Tempo limite"
      : status === "cancelled" ? "Cancelada" : "Resultado";
    var steps = [
      { id: "created", label: "Criada", state: "pending" },
      { id: "running", label: "Em execução", state: "pending" },
      { id: "final", label: finalLabel, state: "pending" },
    ];
    if (["created", "pending", "queued"].indexOf(status) >= 0) {
      steps[0].state = "done";
    } else if (status === "running") {
      steps[0].state = "done"; steps[1].state = "active";
    } else if (TERMINAL.indexOf(status) >= 0) {
      steps[0].state = "done"; steps[1].state = "done";
      steps[2].state = status === "completed" ? "done" : "failed";
    } else {
      steps.forEach(function (s) { s.state = "unknown"; });
    }
    return steps;
  }
  /* Transitions are copied, in backend order, only from trace events
     that declare both a stage and a status. Nothing is inferred. */
  function declaredTransitions(trace, max) {
    if (!trace || !Array.isArray(trace.events)) { return []; }
    var labels = {};
    STAGES.forEach(function (s) { labels[s.id] = s.label; });
    return trace.events.filter(function (event) {
      return event && typeof event.stage === "string" &&
        labels[event.stage] && typeof event.status === "string";
    }).slice(0, max).map(function (event) {
      var state = stageState(event.status);
      return Object.freeze({
        stage: event.stage, stageLabel: labels[event.stage],
        state: state, stateLabel: STAGE_VIEWS[state].label,
        timestamp: safeText(event.timestamp, 80),
      });
    });
  }
  function navigationLinks(executionId) {
    var id = safeId(executionId);
    if (!id) { return []; }
    var encoded = encodeURIComponent(id);
    return [
      { id: "execution", label: "Detalhes da execução",
        href: "#/execution/" + encoded },
      { id: "trace", label: "Trace cognitivo",
        href: "#/trace/" + encoded },
      { id: "memory", label: "Memória", href: "#/memory/" + encoded },
      { id: "knowledge", label: "Conhecimento",
        href: "#/knowledge/" + encoded },
      { id: "learning", label: "Aprendizado",
        href: "#/learning/" + encoded },
      { id: "evolution", label: "Evolução",
        href: "#/evolution/" + encoded },
      { id: "history", label: "Histórico", href: "#/history" },
      { id: "system-status", label: "Status do sistema",
        href: "#/system-status" },
      { id: "query", label: "Nova consulta", href: "#/query" },
    ];
  }
  function mapError(error) {
    var status = error && Number.isInteger(error.status)
      ? error.status : null;
    var kind = error && typeof error.kind === "string" ? error.kind : null;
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
               kind === "infrastructure") { key = "unavailable"; }
    else if (kind === "network") { key = "network"; }
    else if (kind === "contract") { key = "contract"; }
    else if (status !== null && status >= 500) { key = "server"; }
    else { key = "unexpected"; }
    return Object.freeze({
      key: key, status: status, message: ERROR_MESSAGES[key],
      correlationId: safeId(error && error.correlationId),
      executionId: safeId(error && error.executionId),
    });
  }
  function formatTimestamp(value) {
    if (typeof value !== "string" || !value.trim()) { return null; }
    var date = new Date(value);
    if (Number.isNaN(date.getTime())) { return null; }
    try {
      return new Intl.DateTimeFormat("pt-BR", {
        dateStyle: "short", timeStyle: "medium",
      }).format(date);
    } catch (error) { return date.toISOString(); }
  }
  function formatDuration(durationMs) {
    if (!Number.isFinite(durationMs) || durationMs < 0) { return null; }
    if (durationMs < 1000) { return Math.round(durationMs) + " ms"; }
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

  function summarize(models, config) {
    var execution = models.execution || null;
    var stages = stageViews(models.cognitive);
    var byId = {};
    stages.forEach(function (s) { byId[s.id] = s; });
    function itemsSummary(model) {
      if (!model) { return null; }
      var items = Array.isArray(model.items) ? model.items : [];
      return Object.freeze({ total: count(model.total, items.length),
                             shown: items.length });
    }
    var learning = models.learning ? Object.freeze({
      signals: Array.isArray(models.learning.signals)
        ? models.learning.signals.length : 0,
      outcomes: Array.isArray(models.learning.outcomes)
        ? models.learning.outcomes.length : 0,
    }) : null;
    var adaptations = models.evolution &&
      Array.isArray(models.evolution.adaptations)
      ? models.evolution.adaptations : [];
    var evolution = models.evolution ? Object.freeze({
      decisions: Array.isArray(models.evolution.decisions)
        ? models.evolution.decisions.length : 0,
      adaptations: adaptations.length,
      appliedAdaptations: adaptations.filter(function (a) {
        return a && a.applied === true;
      }).length,
    }) : null;
    var trace = models.trace ? Object.freeze({
      events: Array.isArray(models.trace.events)
        ? models.trace.events.length : 0,
      errors: Array.isArray(models.trace.errors)
        ? models.trace.errors.length : 0,
      metrics: Array.isArray(models.trace.metrics)
        ? models.trace.metrics.length : 0,
      transitions: declaredTransitions(models.trace,
                                       config.maxTransitions),
    }) : null;
    var metrics = models.trace && Array.isArray(models.trace.metrics)
      ? models.trace.metrics.filter(function (m) {
          return m && safeText(m.name, 120) &&
            Number.isFinite(m.value);
        }).slice(0, config.maxMetrics).map(function (m) {
          return Object.freeze({
            name: safeText(m.name, 120), value: m.value,
            unit: safeText(m.unit, 40),
          });
        }) : [];
    var system = models.systemStatus ? Object.freeze({
      status: safeText(models.systemStatus.status, 80),
      app: safeText(models.systemStatus.app, 120),
      version: safeCode(models.systemStatus.version),
      environment: ["development", "testing", "staging", "production"]
        .indexOf(models.systemStatus.environment) >= 0
        ? models.systemStatus.environment : null,
    }) : null;
    return Object.freeze({
      execution: execution ? Object.freeze({
        executionId: execution.executionId,
        status: statusView(execution.status),
        createdAt: safeText(execution.createdAt, 80),
        startedAt: safeText(execution.startedAt, 80),
        finishedAt: safeText(execution.finishedAt, 80),
        durationMs: Number.isFinite(execution.durationMs) &&
          execution.durationMs >= 0 ? execution.durationMs : null,
        correlationId: safeId(execution.correlationId),
        errorCode: execution.error ? safeCode(execution.error.code)
          : null,
      }) : null,
      lifecycle: execution ? lifecycleState(execution.status) : [],
      stages: stages,
      stageById: byId,
      activeStage: stages.filter(function (s) {
        return s.state === "active";
      })[0] || null,
      progress: progressFromStages(stages),
      answer: execution && execution.result
        ? safeText(execution.result.answer, config.answerMaxLength)
        : null,
      trace: trace,
      memory: itemsSummary(models.memory),
      knowledge: itemsSummary(models.knowledge),
      learning: learning,
      evolution: evolution,
      performance: Object.freeze({
        durationMs: execution && Number.isFinite(execution.durationMs)
          ? execution.durationMs : null,
        stageDurations: stages.filter(function (s) {
          return s.durationMs !== null;
        }).map(function (s) {
          return Object.freeze({ id: s.id, label: s.label,
                                 durationMs: s.durationMs });
        }),
        metrics: metrics,
      }),
      systemStatus: system,
    });
  }

  function createCognitiveDashboardController(options) {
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
    var now = typeof options.now === "function" ? options.now
      : function () { return new Date().toISOString(); };

    var state = {
      viewState: "idle", executionId: null, models: {},
      sectionErrors: {}, error: null, busy: false,
      pollAttempts: 0, pollingActive: false,
      pollingExhausted: false, lastUpdatedAt: null,
    };
    var loadSeq = 0;
    var pollTimer = null;
    var disposed = false;

    function canRead() {
      return !auth || typeof auth.hasScope !== "function" ||
        auth.hasScope("read");
    }
    function snapshot() {
      var summary = summarize(state.models, config);
      return Object.freeze({
        viewState: state.viewState,
        executionId: state.executionId,
        summary: summary,
        sectionErrors: Object.assign({}, state.sectionErrors),
        partialSections: Object.keys(state.sectionErrors),
        navigation: navigationLinks(state.executionId),
        error: state.error, busy: state.busy,
        canRefresh: Boolean(state.executionId && !state.busy),
        polling: Object.freeze({
          active: state.pollingActive, attempts: state.pollAttempts,
          maxAttempts: config.maxPollAttempts,
          intervalMs: config.pollIntervalMs,
          exhausted: state.pollingExhausted,
        }),
        lastUpdatedAt: state.lastUpdatedAt, config: config,
      });
    }
    function emit() { onChange(snapshot()); }
    function clearPoll() {
      if (pollTimer !== null && clearTimer) { clearTimer(pollTimer); }
      pollTimer = null; state.pollingActive = false;
    }
    function schedulePoll() {
      clearPoll();
      var execution = state.models.execution;
      if (disposed || !execution ||
          NON_TERMINAL.indexOf(execution.status) < 0 ||
          state.pollAttempts >= config.maxPollAttempts || !setTimer) {
        state.pollingExhausted = Boolean(execution &&
          NON_TERMINAL.indexOf(execution.status) >= 0 &&
          state.pollAttempts >= config.maxPollAttempts);
        return;
      }
      state.pollingActive = true;
      pollTimer = setTimer(function () {
        pollTimer = null; state.pollingActive = false;
        state.pollAttempts += 1;
        load(state.executionId, { polling: true });
      }, config.pollIntervalMs);
    }
    function settle(promise) {
      return Promise.resolve(promise).then(
        function (value) { return { ok: true, value: value }; },
        function (error) { return { ok: false, error: error }; });
    }
    function validModel(section, model, id) {
      if (!model || typeof model !== "object") { return false; }
      if (section === "systemStatus") {
        return typeof model.status === "string" && Boolean(model.status);
      }
      return safeId(model.executionId) === id;
    }
    function load(executionId, loadOptions) {
      loadOptions = loadOptions || {};
      var id = safeId(executionId);
      var seq = ++loadSeq;
      clearPoll();
      if (!id) {
        state.viewState = "idle"; state.executionId = null;
        state.models = {}; state.sectionErrors = {}; state.error = null;
        state.busy = false; emit();
        return Promise.resolve(snapshot());
      }
      if (!canRead()) {
        state.viewState = "error"; state.executionId = id;
        state.models = {}; state.sectionErrors = {};
        state.error = mapError({ status: 403, kind: "authorization",
                                 executionId: id });
        state.busy = false; emit();
        return Promise.resolve(snapshot());
      }
      if (!apiClient) {
        state.viewState = "unavailable"; state.executionId = id;
        state.error = mapError({ status: 503, kind: "infrastructure",
                                 executionId: id });
        state.busy = false; emit();
        return Promise.resolve(snapshot());
      }
      if (state.executionId !== id) {
        state.models = {}; state.sectionErrors = {};
        state.pollAttempts = 0;
      }
      state.executionId = id;
      state.busy = true;
      if (!state.models.execution) { state.viewState = "loading"; }
      state.error = null;
      emit();

      var calls = {
        execution: function () { return apiClient.getExecution(id); },
        cognitive: function () { return apiClient.getCognitiveState(id); },
        trace: function () { return apiClient.getExecutionTrace(id); },
        memory: function () { return apiClient.getMemory(id); },
        knowledge: function () { return apiClient.getKnowledge(id); },
        learning: function () { return apiClient.getLearning(id); },
        evolution: function () { return apiClient.getEvolution(id); },
        systemStatus: function () { return apiClient.getSystemStatus(); },
      };
      var pending = SECTIONS.map(function (section) {
        var method = calls[section];
        var promise;
        try { promise = method(); }
        catch (error) { promise = Promise.reject(error); }
        return settle(promise).then(function (result) {
          result.section = section;
          return result;
        });
      });
      return Promise.all(pending).then(function (results) {
        if (disposed || seq !== loadSeq) { return snapshot(); }
        var models = {};
        var errors = {};
        var authFailure = null;
        results.forEach(function (result) {
          if (result.ok && validModel(result.section, result.value, id)) {
            models[result.section] = result.value;
          } else {
            var mapped = mapError(result.ok
              ? { kind: "contract", executionId: id } : result.error);
            errors[result.section] = mapped;
            if (mapped.key === "authentication" ||
                mapped.key === "authorization") {
              authFailure = mapped;
            }
          }
        });
        state.busy = false;
        if (authFailure) {
          /* 401/403 anywhere clears every consolidated datum. */
          state.models = {}; state.sectionErrors = {};
          state.error = authFailure; state.viewState = "error";
          emit(); return snapshot();
        }
        if (!models.execution) {
          var coreError = errors.execution || mapError(
            { kind: "unexpected", executionId: id });
          state.error = coreError;
          state.sectionErrors = errors;
          if (state.models.execution &&
              state.executionId === id && loadOptions.polling) {
            state.viewState = "partial";
          } else {
            state.models = {};
            state.viewState = coreError.key === "unavailable" ||
              coreError.key === "network" ? "unavailable" : "error";
          }
          emit(); schedulePoll(); emit();
          return snapshot();
        }
        state.models = models;
        state.sectionErrors = errors;
        state.error = null;
        state.lastUpdatedAt = now();
        var status = models.execution.status;
        if (Object.keys(errors).length) { state.viewState = "partial"; }
        else if (status === "completed") { state.viewState = "completed"; }
        else if (["failed", "timeout", "cancelled"].indexOf(status) >= 0) {
          state.viewState = "failed";
        } else if (NON_TERMINAL.indexOf(status) >= 0) {
          state.viewState = "running";
        } else { state.viewState = "unknown"; }
        emit(); schedulePoll(); emit();
        return snapshot();
      });
    }
    return Object.freeze({
      load: load,
      refresh: function () {
        state.pollAttempts = 0;
        return load(state.executionId, { refresh: true });
      },
      stop: function () { clearPoll(); emit(); },
      dispose: function () {
        disposed = true; loadSeq += 1; clearPoll();
      },
      getState: snapshot,
    });
  }

  return Object.freeze({
    STAGES: STAGES, SECTIONS: SECTIONS,
    validateConfig: validateConfig, statusView: statusView,
    stageViews: stageViews, progressFromStages: progressFromStages,
    lifecycleState: lifecycleState,
    declaredTransitions: declaredTransitions,
    navigationLinks: navigationLinks, mapError: mapError,
    formatTimestamp: formatTimestamp, formatDuration: formatDuration,
    summarize: summarize,
    createCognitiveDashboardController:
      createCognitiveDashboardController,
  });
});
