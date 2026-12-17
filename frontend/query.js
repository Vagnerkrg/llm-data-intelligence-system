/* Query Interface — issue #105.
 *
 * Vanilla, dependency-free query state layer over the Application Shell
 * (#102), the API Client Layer (#103) and Authentication &
 * Authorization UI (#104). The UI only collects the question and
 * submits it through the injected API client (POST /ask); it never
 * implements reasoning/planning, never executes tools and never
 * touches Memory/Knowledge directly. The API remains the source of
 * truth: frontend validation is UX only and never replaces backend
 * validation.
 *
 * Safety rules:
 * - No secret is accepted, stored or rendered here; configuration
 *   with secret-like keys is rejected hard.
 * - Error messages shown to the user are fixed, sanitized texts per
 *   status/kind — backend detail, stack traces and internals are
 *   never displayed.
 * - Recent history lives in memory only (never web storage) and can
 *   be cleared; it holds the question text the user typed in this
 *   tab plus the execution_id the API returned.
 * - Cancellation aborts the in-flight request via AbortController
 *   when the client supports a signal; it does not claim the
 *   backend execution was cancelled.
 */
"use strict";

(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.LlmQuery = api;
  }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY_PATTERN =
    /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;

  /* UI-side size limit (UX guardrail). The backend limit, when
     published, remains authoritative; a 400/422 from the API is
     handled as a validation error below. */
  var DEFAULT_MAX_LENGTH = 4000;
  var MIN_MAX_LENGTH = 100;
  var MAX_MAX_LENGTH = 20000;
  var DEFAULT_RECENT_LIMIT = 5;

  var QUERY_STATUSES = [
    "initial", "empty", "ready", "loading", "processing",
    "success", "error", "timeout", "cancelled",
  ];

  /* Static, generic examples — no user or business data invented. */
  var QUERY_EXAMPLES = Object.freeze([
    "Quais foram as vendas totais por mês no último ano?",
    "Quais produtos tiveram maior crescimento de receita?",
    "Mostre os clientes com maior valor de compras no trimestre.",
  ]);

  /* Cognitive pipeline shown as textual state, never color alone.
     Stages beyond "accepted" are only marked from API-declared
     execution status; the UI does not guess progress. */
  var PIPELINE_STAGES = Object.freeze([
    { id: "accepted", label: "Solicitação aceita" },
    { id: "cognitive", label: "Execução cognitiva em andamento" },
    { id: "evaluation", label: "Avaliação" },
    { id: "learning", label: "Aprendizado" },
    { id: "evolution", label: "Evolução" },
  ]);

  /* Fixed sanitized messages. Backend detail is never interpolated. */
  var ERROR_MESSAGES = Object.freeze({
    validation:
      "A consulta não foi aceita. Revise o texto e tente novamente.",
    authentication:
      "Sua sessão não está autenticada ou expirou. Entre novamente.",
    authorization:
      "Você não tem permissão para enviar consultas.",
    timeout:
      "A consulta demorou demais e foi interrompida. " +
      "Tente novamente; se persistir, avise o suporte.",
    unavailable:
      "O serviço está temporariamente indisponível. " +
      "Tente novamente em alguns instantes.",
    server:
      "Ocorreu um erro interno ao processar a consulta. " +
      "Tente novamente; se persistir, avise o suporte.",
    network:
      "Não foi possível comunicar com o serviço. " +
      "Verifique a conexão e tente novamente.",
    cancelled: "Envio cancelado. Nenhuma nova consulta foi enviada.",
    contract:
      "A resposta do serviço veio em formato inesperado. " +
      "Tente novamente; se persistir, avise o suporte.",
    unexpected:
      "Algo deu errado ao enviar a consulta. Tente novamente.",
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
    var maxLength = Number.isInteger(raw.queryMaxLength) &&
      raw.queryMaxLength >= MIN_MAX_LENGTH &&
      raw.queryMaxLength <= MAX_MAX_LENGTH
      ? raw.queryMaxLength : DEFAULT_MAX_LENGTH;
    var recentLimit = Number.isInteger(raw.queryRecentLimit) &&
      raw.queryRecentLimit >= 0 && raw.queryRecentLimit <= 20
      ? raw.queryRecentLimit : DEFAULT_RECENT_LIMIT;
    return Object.freeze({
      maxLength: maxLength,
      recentLimit: recentLimit,
    });
  }

  /* Frontend validation (UX). Returns {valid, value, error} where
     value is the trimmed query and error is a safe message. */
  function validateQuery(input, config) {
    var maxLength = (config && config.maxLength) || DEFAULT_MAX_LENGTH;
    if (typeof input !== "string") {
      return { valid: false, value: "",
               error: "Digite uma pergunta para analisar." };
    }
    var value = input.trim();
    if (!value) {
      return { valid: false, value: "",
               error: "Digite uma pergunta para analisar." };
    }
    if (value.length > maxLength) {
      return {
        valid: false,
        value: value,
        error: "A pergunta excede o limite de " + maxLength +
          " caracteres (" + value.length + " digitados).",
      };
    }
    /* Control characters (except tab/newline) are rejected here;
       the backend re-validates everything regardless. */
    if (/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/.test(value)) {
      return { valid: false, value: value,
               error: "A pergunta contém caracteres não permitidos." };
    }
    return { valid: true, value: value, error: null };
  }

  /* Map an API client error to a safe UI outcome. Distinct handling
     for 400/422 (validation), 401, 403, 500, 503 and timeout, as the
     issue requires; unknown failures stay generic. */
  function mapError(error) {
    var status = error && Number.isInteger(error.status)
      ? error.status : null;
    var kind = error && typeof error.kind === "string"
      ? error.kind : null;
    var key;
    if (kind === "cancelled") { key = "cancelled"; }
    else if (kind === "timeout" || status === 408 || status === 504) {
      key = "timeout";
    } else if (status === 400 || status === 422 ||
               kind === "validation") {
      key = "validation";
    } else if (status === 401 || kind === "authentication") {
      key = "authentication";
    } else if (status === 403 || kind === "authorization") {
      key = "authorization";
    } else if (status === 503 || status === 502 ||
               kind === "infrastructure") {
      key = "unavailable";
    } else if (status !== null && status >= 500) { key = "server"; }
    else if (kind === "network") { key = "network"; }
    else if (kind === "contract") { key = "contract"; }
    else { key = "unexpected"; }
    return Object.freeze({
      key: key,
      status: status,
      message: ERROR_MESSAGES[key],
      /* Correlation/execution ids are safe identifiers the user can
         quote to support; nothing else from the error is shown. */
      correlationId: safeId(error && error.correlationId),
      executionId: safeId(error && error.executionId),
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

  /* Pipeline view-model from API-declared execution status only. */
  function pipelineState(executionStatus) {
    return PIPELINE_STAGES.map(function (stage, index) {
      var state = "pending";
      if (executionStatus === "pending" ||
          executionStatus === "running") {
        state = index === 0 ? "done"
          : index === 1 ? "active" : "pending";
      } else if (executionStatus === "completed") {
        state = "done";
      } else if (executionStatus === "failed" ||
                 executionStatus === "cancelled") {
        state = index === 0 ? "done" : "pending";
      }
      return { id: stage.id, label: stage.label, state: state };
    });
  }

  function createQueryController(options) {
    options = options || {};
    var config = validateConfig(options.config || {});
    var apiClient = options.apiClient || null;
    var auth = options.auth || null;
    var onChange = typeof options.onChange === "function"
      ? options.onChange : function () {};
    var AbortCtor = options.AbortController ||
      (typeof AbortController !== "undefined" ? AbortController : null);

    var state = {
      status: "initial",
      query: "",
      validationError: null,
      error: null,
      executionId: null,
      executionStatus: null,
      correlationId: null,
      recent: [],
    };
    var abortController = null;
    var submitSeq = 0;

    function snapshot() {
      return Object.freeze({
        status: state.status,
        query: state.query,
        validationError: state.validationError,
        error: state.error,
        executionId: state.executionId,
        executionStatus: state.executionStatus,
        correlationId: state.correlationId,
        recent: state.recent.slice(),
        maxLength: config.maxLength,
        busy: state.status === "loading" ||
          state.status === "processing",
      });
    }

    function emit() { onChange(snapshot()); }

    function setQuery(text) {
      state.query = typeof text === "string" ? text : "";
      if (state.status === "initial" || state.status === "empty" ||
          state.status === "ready" || state.status === "error" ||
          state.status === "timeout" || state.status === "cancelled" ||
          state.status === "success") {
        var check = validateQuery(state.query, config);
        state.status = !state.query.trim() ? "empty"
          : check.valid ? "ready" : "empty";
        state.validationError = state.query.trim() && !check.valid
          ? check.error : null;
        if (state.status === "ready") { state.error = null; }
      }
      emit();
      return snapshot();
    }

    function canSubmit() {
      if (state.status === "loading" ||
          state.status === "processing") {
        return false;
      }
      /* Authorization reflection (UX): without the execute scope the
         submit stays disabled; the backend still re-checks. */
      if (auth && typeof auth.hasScope === "function" &&
          !auth.hasScope("execute")) {
        return false;
      }
      return validateQuery(state.query, config).valid;
    }

    function remember(query, executionId) {
      if (config.recentLimit === 0) { return; }
      state.recent = state.recent.filter(function (item) {
        return item.query !== query;
      });
      state.recent.unshift({
        query: query, executionId: executionId || null,
      });
      state.recent = state.recent.slice(0, config.recentLimit);
    }

    function submit() {
      var check = validateQuery(state.query, config);
      if (!check.valid) {
        state.status = "empty";
        state.validationError = check.error;
        emit();
        return Promise.resolve(snapshot());
      }
      if (state.status === "loading" ||
          state.status === "processing") {
        return Promise.resolve(snapshot()); /* no duplicate submit */
      }
      if (auth && typeof auth.hasScope === "function" &&
          !auth.hasScope("execute")) {
        state.status = "error";
        state.error = mapError({ status: 403 });
        emit();
        return Promise.resolve(snapshot());
      }
      if (!apiClient || typeof apiClient.ask !== "function") {
        state.status = "error";
        state.error = mapError({ status: 503 });
        emit();
        return Promise.resolve(snapshot());
      }
      var seq = ++submitSeq;
      state.status = "loading";
      state.validationError = null;
      state.error = null;
      state.executionId = null;
      state.executionStatus = null;
      abortController = AbortCtor ? new AbortCtor() : null;
      emit();
      var callOptions = abortController
        ? { signal: abortController.signal } : {};
      return Promise.resolve()
        .then(function () {
          state.status = "processing";
          emit();
          return apiClient.ask({ query: check.value }, callOptions);
        })
        .then(function (execution) {
          if (seq !== submitSeq) { return snapshot(); }
          var executionId = safeId(execution &&
            execution.executionId);
          if (!executionId) {
            state.status = "error";
            state.error = mapError({ kind: "contract" });
            emit();
            return snapshot();
          }
          state.status = "success";
          state.executionId = executionId;
          state.executionStatus =
            typeof execution.status === "string"
              ? execution.status : null;
          state.correlationId = safeId(execution.correlationId) ||
            safeId(execution.meta && execution.meta.correlationId);
          remember(check.value, executionId);
          if (auth && typeof auth.setContext === "function") {
            auth.setContext({
              correlationId: state.correlationId,
              executionId: executionId,
            });
          }
          emit();
          return snapshot();
        })
        .catch(function (error) {
          if (seq !== submitSeq) { return snapshot(); }
          var mapped = mapError(error);
          state.error = mapped;
          state.correlationId = mapped.correlationId;
          if (mapped.executionId) {
            state.executionId = mapped.executionId;
          }
          state.status = mapped.key === "timeout" ? "timeout"
            : mapped.key === "cancelled" ? "cancelled" : "error";
          /* 401/403 reaction (session clearing / forbidden view)
             belongs to the auth layer (#104); the shell hook also
             routes it. Nothing is duplicated here. */
          emit();
          return snapshot();
        })
        .then(function (result) {
          if (seq === submitSeq) { abortController = null; }
          return result;
        });
    }

    function cancel() {
      if (!abortController) { return snapshot(); }
      submitSeq += 1; /* late responses are ignored */
      abortController.abort();
      abortController = null;
      state.status = "cancelled";
      state.error = mapError({ kind: "cancelled" });
      emit();
      return snapshot();
    }

    function clearRecent() {
      state.recent = [];
      emit();
      return snapshot();
    }

    function reset() {
      if (state.status === "loading" ||
          state.status === "processing") {
        return snapshot();
      }
      state.status = "initial";
      state.query = "";
      state.validationError = null;
      state.error = null;
      state.executionId = null;
      state.executionStatus = null;
      state.correlationId = null;
      emit();
      return snapshot();
    }

    return Object.freeze({
      getState: snapshot,
      setQuery: setQuery,
      canSubmit: canSubmit,
      submit: submit,
      cancel: cancel,
      clearRecent: clearRecent,
      reset: reset,
      config: config,
    });
  }

  return Object.freeze({
    QUERY_STATUSES: QUERY_STATUSES,
    QUERY_EXAMPLES: QUERY_EXAMPLES,
    PIPELINE_STAGES: PIPELINE_STAGES,
    ERROR_MESSAGES: ERROR_MESSAGES,
    DEFAULT_MAX_LENGTH: DEFAULT_MAX_LENGTH,
    validateConfig: validateConfig,
    validateQuery: validateQuery,
    mapError: mapError,
    pipelineState: pipelineState,
    createQueryController: createQueryController,
  });
});
