/* Execution Dashboard — issue #106.
 *
 * Vanilla, dependency-free state layer over the Application Shell
 * (#102), API Client Layer (#103), Authentication & Authorization UI
 * (#104) and Query Interface (#105). It consumes only the public
 * execution/cognitive-state models returned by the API client. The
 * backend is the source of truth: this module never executes
 * cognitive logic, never invents progress/timestamps/results and
 * never calls fetch directly.
 *
 * Polling is bounded, non-overlapping and stops on terminal states,
 * authorization/not-found failures, route exit (stop/dispose) or when
 * the configured attempt budget is exhausted. Cancellation is only
 * offered when an injected API client explicitly exposes
 * cancelExecution(); no cancellation endpoint is invented here.
 */
"use strict";

(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.LlmExecution = api;
  }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY_PATTERN =
    /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var SECRET_VALUE_PATTERN =
    /(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16})/;

  var DEFAULT_POLL_INTERVAL_MS = 3000;
  var MIN_POLL_INTERVAL_MS = 1000;
  var MAX_POLL_INTERVAL_MS = 60000;
  var DEFAULT_MAX_POLL_ATTEMPTS = 40;
  var MAX_POLL_ATTEMPTS = 300;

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

  var STATUS_VIEWS = Object.freeze({
    created: { label: "Criada", tone: "neutral", mark: "○" },
    pending: { label: "Aguardando execução", tone: "neutral", mark: "○" },
    queued: { label: "Na fila", tone: "neutral", mark: "○" },
    running: { label: "Em execução", tone: "active", mark: "●" },
    completed: { label: "Concluída", tone: "success", mark: "✓" },
    failed: { label: "Falhou", tone: "error", mark: "✕" },
    timeout: { label: "Tempo limite excedido", tone: "warning", mark: "◷" },
    cancelled: { label: "Cancelada", tone: "warning", mark: "■" },
    unknown: { label: "Estado desconhecido", tone: "warning", mark: "?" },
  });

  /* Cognitive stages published by the API Client (#103), in contract
     order. Labels are presentation only; stage state comes from the
     cognitive-state response. */
  var COGNITIVE_STAGES = Object.freeze([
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

  var STAGE_STATUS_VIEWS = Object.freeze({
    done: { label: "concluído", mark: "✓" },
    active: { label: "em andamento", mark: "●" },
    pending: { label: "aguardando", mark: "○" },
    failed: { label: "falhou", mark: "✕" },
    skipped: { label: "ignorado", mark: "–" },
    unknown: { label: "estado desconhecido", mark: "?" },
  });

  var NAVIGATION = Object.freeze([
    { id: "trace", label: "Trace cognitivo" },
    { id: "memory", label: "Memória" },
    { id: "knowledge", label: "Conhecimento" },
    { id: "learning", label: "Aprendizado" },
    { id: "evolution", label: "Evolução" },
  ]);

  var ERROR_MESSAGES = Object.freeze({
    authentication:
      "Sua sessão não está autenticada ou expirou. Entre novamente.",
    authorization:
      "Você não tem permissão para acompanhar esta execução.",
    not_found: "Execução não encontrada.",
    timeout:
      "A atualização da execução demorou demais. " +
      "Tente atualizar manualmente.",
    unavailable:
      "O serviço de execuções está temporariamente indisponível. " +
      "Tente novamente em alguns instantes.",
    network:
      "Não foi possível comunicar com o serviço de execuções. " +
      "Verifique a conexão e tente novamente.",
    cancelled: "A atualização foi interrompida.",
    contract:
      "A resposta do serviço veio em formato inesperado. " +
      "Tente novamente; se persistir, avise o suporte.",
    server:
      "Ocorreu um erro interno ao carregar a execução. " +
      "Tente novamente; se persistir, avise o suporte.",
    unexpected:
      "Algo deu errado ao carregar a execução. Tente novamente.",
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
    var interval = Number.isInteger(raw.executionPollIntervalMs) &&
      raw.executionPollIntervalMs >= MIN_POLL_INTERVAL_MS &&
      raw.executionPollIntervalMs <= MAX_POLL_INTERVAL_MS
      ? raw.executionPollIntervalMs : DEFAULT_POLL_INTERVAL_MS;
    var maxAttempts =
      Number.isInteger(raw.executionPollMaxAttempts) &&
      raw.executionPollMaxAttempts >= 0 &&
      raw.executionPollMaxAttempts <= MAX_POLL_ATTEMPTS
        ? raw.executionPollMaxAttempts : DEFAULT_MAX_POLL_ATTEMPTS;
    return Object.freeze({
      pollIntervalMs: interval,
      maxPollAttempts: maxAttempts,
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
    return text.slice(0, maxLength || 20000);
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

  function statusView(status) {
    var known = EXECUTION_STATUSES.indexOf(status) >= 0;
    var view = STATUS_VIEWS[known ? status : "unknown"];
    return Object.freeze({
      status: known ? status : "unknown",
      rawStatus: typeof status === "string" ? status : null,
      label: view.label,
      tone: view.tone,
      mark: view.mark,
      terminal: isTerminalStatus(status),
      nonTerminal: isNonTerminalStatus(status),
    });
  }

  /* Lifecycle is a visualization of the declared status only. It
     does not claim that a stage/timestamp exists in the backend. */
  function lifecycleState(status) {
    var finalLabel = "Resultado";
    if (status === "completed") { finalLabel = "Concluída"; }
    if (status === "failed") { finalLabel = "Falhou"; }
    if (status === "timeout") { finalLabel = "Tempo limite"; }
    if (status === "cancelled") { finalLabel = "Cancelada"; }
    var steps = [
      { id: "created", label: "Criada", state: "pending" },
      { id: "running", label: "Em execução", state: "pending" },
      { id: "final", label: finalLabel, state: "pending" },
    ];
    if (status === "created" || status === "pending" ||
        status === "queued") {
      steps[0].state = "done";
    } else if (status === "running") {
      steps[0].state = "done";
      steps[1].state = "active";
    } else if (isTerminalStatus(status)) {
      steps[0].state = "done";
      steps[1].state = "done";
      steps[2].state = status === "completed" ? "done" : "failed";
    } else {
      steps.forEach(function (step) { step.state = "unknown"; });
    }
    return steps;
  }

  function stageState(rawStatus) {
    var status = typeof rawStatus === "string"
      ? rawStatus.trim().toLowerCase() : "";
    if (["completed", "complete", "succeeded", "success", "done"]
        .indexOf(status) >= 0) {
      return "done";
    }
    if (["running", "active", "in_progress", "in-progress",
         "processing"].indexOf(status) >= 0) {
      return "active";
    }
    if (["not_started", "not-started", "pending", "created",
         "queued", "waiting"].indexOf(status) >= 0) {
      return "pending";
    }
    if (["failed", "failure", "error", "timeout", "cancelled"]
        .indexOf(status) >= 0) {
      return "failed";
    }
    if (["skipped", "skip", "not_applicable"].indexOf(status) >= 0) {
      return "skipped";
    }
    return "unknown";
  }

  function cognitiveStageViews(cognitiveState) {
    if (!cognitiveState || typeof cognitiveState !== "object" ||
        !cognitiveState.stages ||
        typeof cognitiveState.stages !== "object") {
      return [];
    }
    return COGNITIVE_STAGES.map(function (stage) {
      var raw = cognitiveState.stages[stage.id] || {};
      var state = stageState(raw.status);
      var view = STAGE_STATUS_VIEWS[state];
      return Object.freeze({
        id: stage.id,
        label: stage.label,
        state: state,
        stateLabel: view.label,
        mark: view.mark,
        startedAt: safeText(raw.startedAt, 80),
        completedAt: safeText(raw.completedAt, 80),
        durationMs: Number.isFinite(raw.durationMs) &&
          raw.durationMs >= 0 ? raw.durationMs : null,
      });
    });
  }

  /* Progress is reported only as explicit cognitive stages marked
     completed by the backend. No percentage is fabricated when the
     cognitive state is unavailable. */
  function progressFromStages(stages) {
    if (!Array.isArray(stages) || !stages.length) { return null; }
    var completed = stages.filter(function (stage) {
      return stage.state === "done";
    }).length;
    return Object.freeze({
      completed: completed,
      total: stages.length,
      percent: Math.round((completed / stages.length) * 100),
      label: completed + " de " + stages.length +
        " etapas cognitivas concluídas",
    });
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

  function metadataEntries(metadata, limit) {
    var entries = [];
    var max = Number.isInteger(limit) && limit > 0 ? limit : 24;

    function visit(value, path, depth) {
      if (entries.length >= max || depth > 3) { return; }
      if (value === null || value === undefined) {
        entries.push({ key: path, value: "não informado" });
        return;
      }
      if (typeof value === "string") {
        var text = safeText(value, 500);
        if (text) { entries.push({ key: path, value: text }); }
        return;
      }
      if (typeof value === "number" && Number.isFinite(value) ||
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

  function navigationLinks(executionId) {
    var id = safeId(executionId);
    if (!id) { return []; }
    return NAVIGATION.map(function (item) {
      return Object.freeze({
        id: item.id,
        label: item.label,
        href: "#/" + item.id + "/" + encodeURIComponent(id),
      });
    });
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

  function contractError(executionId) {
    return {
      kind: "contract",
      status: null,
      executionId: executionId || null,
    };
  }

  function normalizeExecutionModel(raw, requestedId) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      throw contractError(requestedId);
    }
    var executionId = safeId(raw.executionId);
    if (!executionId || executionId !== requestedId ||
        typeof raw.status !== "string" || !raw.status.trim()) {
      throw contractError(requestedId);
    }
    var result = raw.result && typeof raw.result === "object" &&
      !Array.isArray(raw.result) ? raw.result : null;
    var error = raw.error && typeof raw.error === "object" &&
      !Array.isArray(raw.error) ? raw.error : null;
    return Object.freeze({
      executionId: executionId,
      status: raw.status.trim().toLowerCase(),
      createdAt: safeText(raw.createdAt, 80),
      startedAt: safeText(raw.startedAt, 80),
      finishedAt: safeText(raw.finishedAt, 80),
      durationMs: Number.isFinite(raw.durationMs) &&
        raw.durationMs >= 0 ? raw.durationMs : null,
      correlationId: safeId(raw.correlationId),
      metadata: raw.metadata && typeof raw.metadata === "object" &&
        !Array.isArray(raw.metadata) ? raw.metadata : {},
      result: result ? Object.freeze({
        answer: safeText(result.answer, 50000),
        data: result.data && typeof result.data === "object" &&
          !Array.isArray(result.data) ? result.data : {},
        metadata: result.metadata &&
          typeof result.metadata === "object" &&
          !Array.isArray(result.metadata) ? result.metadata : {},
      }) : null,
      error: error ? Object.freeze({
        code: safeCode(error.code),
        /* Backend error message/details are deliberately not copied
           into the dashboard model. */
      }) : null,
    });
  }

  function normalizeCognitiveModel(raw, requestedId) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw) ||
        safeId(raw.executionId) !== requestedId ||
        !raw.stages || typeof raw.stages !== "object" ||
        Array.isArray(raw.stages)) {
      throw contractError(requestedId);
    }
    return Object.freeze({
      executionId: requestedId,
      executionStatus: typeof raw.executionStatus === "string"
        ? raw.executionStatus.trim().toLowerCase() : null,
      stages: raw.stages,
    });
  }

  function createExecutionController(options) {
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
      execution: null,
      cognitiveState: null,
      stages: [],
      progress: null,
      error: null,
      cognitiveError: null,
      consistencyWarning: null,
      busy: false,
      refreshing: false,
      cancelling: false,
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

    function canCancel() {
      var execution = state.execution;
      return Boolean(
        apiClient && typeof apiClient.cancelExecution === "function" &&
        execution && isNonTerminalStatus(execution.status) &&
        (!auth || typeof auth.hasScope !== "function" ||
         auth.hasScope("execute")));
    }

    function snapshot() {
      var execution = state.execution;
      return Object.freeze({
        viewState: state.viewState,
        executionId: state.executionId,
        execution: execution,
        status: execution ? statusView(execution.status) : null,
        lifecycle: execution ? lifecycleState(execution.status) : [],
        cognitiveState: state.cognitiveState,
        stages: state.stages.slice(),
        progress: state.progress,
        answer: execution && execution.result
          ? execution.result.answer : null,
        metadataEntries: execution
          ? metadataEntries(execution.metadata) : [],
        resultMetadataEntries: execution && execution.result
          ? metadataEntries(execution.result.metadata) : [],
        navigation: navigationLinks(state.executionId),
        error: state.error,
        cognitiveError: state.cognitiveError,
        consistencyWarning: state.consistencyWarning,
        busy: state.busy,
        refreshing: state.refreshing,
        cancelling: state.cancelling,
        canRefresh: Boolean(state.executionId && !state.busy &&
          !state.cancelling),
        canCancel: canCancel() && !state.busy && !state.cancelling,
        cancelSupported: Boolean(apiClient &&
          typeof apiClient.cancelExecution === "function"),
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

    function viewStateForExecution(execution, partial) {
      if (partial) { return "partial"; }
      if (!execution) { return "error"; }
      if (execution.status === "completed") { return "completed"; }
      if (execution.status === "failed" ||
          execution.status === "cancelled") {
        return "failed";
      }
      if (execution.status === "timeout") { return "timeout"; }
      if (isNonTerminalStatus(execution.status)) { return "running"; }
      return "unknown";
    }

    function schedulePoll() {
      clearPollTimer();
      if (disposed || !state.executionId || !state.execution ||
          !isNonTerminalStatus(state.execution.status) ||
          state.pollAttempts >= config.maxPollAttempts ||
          !setTimer) {
        state.pollingExhausted = Boolean(
          state.execution &&
          isNonTerminalStatus(state.execution.status) &&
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

    function fail(error, requestedId) {
      var mapped = mapError(error);
      var hasPrevious = Boolean(state.execution &&
        state.executionId === requestedId);
      state.error = mapped;
      state.busy = false;
      state.refreshing = false;
      if (mapped.key === "not_found") {
        state.viewState = "not_found";
        state.execution = null;
        state.cognitiveState = null;
        state.stages = [];
        state.progress = null;
        clearPollTimer();
      } else if (mapped.key === "authentication" ||
                 mapped.key === "authorization") {
        state.viewState = "error";
        state.execution = null;
        state.cognitiveState = null;
        state.stages = [];
        state.progress = null;
        clearPollTimer();
      } else if (hasPrevious) {
        /* Keep the last backend-declared state visible and mark it
           partial/stale instead of replacing it with invented data. */
        state.viewState = "partial";
        schedulePoll();
      } else if (mapped.key === "timeout") {
        state.viewState = "timeout";
        clearPollTimer();
      } else if (mapped.key === "unavailable" ||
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
        state.execution = null;
        state.cognitiveState = null;
        state.stages = [];
        state.progress = null;
        state.error = null;
        state.cognitiveError = null;
        state.viewState = "idle";
        state.busy = false;
        state.refreshing = false;
        emit();
        return Promise.resolve(snapshot());
      }
      if (state.executionId !== id) {
        state.execution = null;
        state.cognitiveState = null;
        state.stages = [];
        state.progress = null;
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
      state.cognitiveError = null;
      state.consistencyWarning = null;

      if (!canRead()) {
        return Promise.resolve(fail(
          { kind: "authorization", status: 403, executionId: id }, id));
      }
      if (!apiClient || typeof apiClient.getExecution !== "function") {
        return Promise.resolve(fail(
          { kind: "infrastructure", status: 503, executionId: id }, id));
      }

      var seq = ++loadSeq;
      state.busy = true;
      state.refreshing = Boolean(state.execution);
      if (!state.execution) { state.viewState = "loading"; }
      emit();

      abortController = AbortCtor ? new AbortCtor() : null;
      var callOptions = abortController
        ? { signal: abortController.signal } : {};
      var executionModel = null;

      return Promise.resolve()
        .then(function () {
          return apiClient.getExecution(id, callOptions);
        })
        .then(function (rawExecution) {
          if (seq !== loadSeq || disposed) { return null; }
          executionModel = normalizeExecutionModel(rawExecution, id);
          state.execution = executionModel;
          state.lastUpdatedAt = new Date().toISOString();
          if (typeof apiClient.getCognitiveState !== "function") {
            throw {
              kind: "infrastructure", status: 503, executionId: id,
              cognitiveOnly: true,
            };
          }
          return apiClient.getCognitiveState(id, callOptions);
        })
        .then(function (rawCognitive) {
          if (seq !== loadSeq || disposed || !executionModel) {
            return snapshot();
          }
          var cognitive = normalizeCognitiveModel(rawCognitive, id);
          state.cognitiveState = cognitive;
          state.stages = cognitiveStageViews(cognitive);
          state.progress = progressFromStages(state.stages);
          state.cognitiveError = null;
          state.consistencyWarning =
            cognitive.executionStatus &&
            cognitive.executionStatus !== executionModel.status
              ? "O estado cognitivo retornado difere do estado " +
                "principal da execução; o estado principal foi " +
                "mantido como referência."
              : null;
          state.viewState = viewStateForExecution(
            executionModel, Boolean(state.consistencyWarning));
          state.busy = false;
          state.refreshing = false;
          schedulePoll();
          emit();
          return snapshot();
        })
        .catch(function (error) {
          if (seq !== loadSeq || disposed) { return snapshot(); }
          var mapped = mapError(error);
          if (executionModel &&
              mapped.key !== "authentication" &&
              mapped.key !== "authorization" &&
              mapped.key !== "not_found") {
            /* Execution is real backend data; only the cognitive
               section is unavailable, so this is a partial state. */
            state.execution = executionModel;
            state.cognitiveState = null;
            state.stages = [];
            state.progress = null;
            state.cognitiveError = mapped;
            state.error = null;
            state.viewState = "partial";
            state.busy = false;
            state.refreshing = false;
            state.lastUpdatedAt = new Date().toISOString();
            schedulePoll();
            emit();
            return snapshot();
          }
          return fail(error, id);
        });
    }

    function refresh() {
      if (!state.executionId || state.busy || state.cancelling) {
        return Promise.resolve(snapshot());
      }
      return load(state.executionId, { manual: true });
    }

    function cancel() {
      if (!canCancel() || state.busy || state.cancelling) {
        return Promise.resolve(snapshot());
      }
      var id = state.executionId;
      state.cancelling = true;
      clearPollTimer();
      emit();
      return Promise.resolve()
        .then(function () { return apiClient.cancelExecution(id); })
        .then(function () {
          state.cancelling = false;
          return load(id, { manual: true });
        })
        .catch(function (error) {
          state.cancelling = false;
          return fail(error, id);
        });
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
      cancel: cancel,
      stop: stop,
      dispose: dispose,
      getState: snapshot,
      canCancel: canCancel,
    });
  }

  return Object.freeze({
    EXECUTION_STATUSES: EXECUTION_STATUSES,
    NON_TERMINAL_STATUSES: NON_TERMINAL_STATUSES,
    TERMINAL_STATUSES: TERMINAL_STATUSES,
    COGNITIVE_STAGES: COGNITIVE_STAGES,
    NAVIGATION: NAVIGATION,
    ERROR_MESSAGES: ERROR_MESSAGES,
    validateConfig: validateConfig,
    safeId: safeId,
    statusView: statusView,
    lifecycleState: lifecycleState,
    stageState: stageState,
    cognitiveStageViews: cognitiveStageViews,
    progressFromStages: progressFromStages,
    formatTimestamp: formatTimestamp,
    formatDuration: formatDuration,
    metadataEntries: metadataEntries,
    navigationLinks: navigationLinks,
    mapError: mapError,
    createExecutionController: createExecutionController,
  });
});
