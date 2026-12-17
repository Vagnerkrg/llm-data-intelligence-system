/* UI Error & Loading States — issue #111.
 * Vanilla, dependency-free, offline-friendly. One explicit state model
 * for every async region (shell, query, execution, trace, memory,
 * knowledge, learning, evolution, history). Backend remains source of
 * truth; the API Client (#103) remains responsible for communication.
 * This layer only classifies outcomes and renders safe feedback: it
 * never copies backend/internal messages, stack traces, secrets or
 * credentials into the UI, and retry is always bounded. Empty,
 * unavailable and error stay distinct; 401 differs from 403; timeout
 * differs from server error. */
"use strict";
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) { root.LlmStates = api; root.LlmUiStates = api; }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY = /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var UI_STATES = Object.freeze([
    "idle", "loading", "success", "empty", "partial", "unavailable",
    "error", "retry", "timeout", "cancelled",
  ]);
  /* Surfaces integrated with this model (#102 shell, #103 API client,
   * #105 query, #106 execution, #107 trace, #108 memory/knowledge,
   * #109 learning/evolution, #110 history). */
  var INTEGRATION_SURFACES = Object.freeze([
    "shell", "api_client", "query", "execution", "trace", "memory",
    "knowledge", "learning", "evolution", "history",
  ]);

  /* Predictable transitions. Terminal-ish states can always start a
   * new load (refresh); retry must pass through loading again. */
  var TRANSITIONS = Object.freeze({
    idle: ["loading", "empty", "unavailable", "error", "timeout",
      "cancelled"],
    loading: ["success", "empty", "partial", "unavailable", "error",
      "timeout", "cancelled"],
    success: ["loading", "partial", "empty", "unavailable", "error",
      "timeout", "cancelled", "idle"],
    empty: ["loading", "success", "unavailable", "error", "timeout",
      "cancelled", "idle"],
    partial: ["loading", "success", "empty", "unavailable", "error",
      "timeout", "cancelled", "idle"],
    unavailable: ["loading", "retry", "success", "empty", "error",
      "timeout", "cancelled", "idle"],
    error: ["retry", "loading", "unavailable", "timeout", "cancelled",
      "idle"],
    retry: ["loading", "error", "cancelled", "timeout", "unavailable"],
    timeout: ["retry", "loading", "unavailable", "error", "cancelled",
      "idle"],
    cancelled: ["loading", "idle", "retry"],
  });

  function canTransition(from, to) {
    return UI_STATES.indexOf(from) >= 0 && UI_STATES.indexOf(to) >= 0 &&
      (from === to || TRANSITIONS[from].indexOf(to) >= 0);
  }

  /* Translate a view's own state vocabulary (#105-#110) into this
   * model, so every surface reports the same explicit state. Unknown
   * values fail closed to "error", never to success. */
  var VIEW_STATE_MAP = Object.freeze({
    idle: "idle", initial: "idle", loading: "loading",
    processing: "loading", refreshing: "loading", retry: "retry",
    ready: "success", success: "success", completed: "success",
    succeeded: "success", empty: "empty", partial: "partial",
    unavailable: "unavailable", not_found: "unavailable",
    error: "error", failed: "error", unknown: "error",
    timeout: "timeout", cancelled: "cancelled", canceled: "cancelled",
  });
  function mapViewState(viewState) {
    return VIEW_STATE_MAP[String(viewState || "").toLowerCase()] ||
      "error";
  }

  function validateConfig(raw) {
    raw = raw || {};
    if (typeof raw !== "object" || Array.isArray(raw)) {
      throw new Error("configuração inválida");
    }
    Object.keys(raw).forEach(function (key) {
      if (SECRET_KEY.test(key)) {
        throw new Error("configuração do frontend não pode conter segredos");
      }
    });
    function bounded(value, min, max, fallback) {
      return Number.isInteger(value) && value >= min && value <= max
        ? value : fallback;
    }
    return Object.freeze({
      retryMaxAttempts: bounded(raw.uiRetryMaxAttempts, 1, 5, 3),
      retryBaseDelayMs: bounded(raw.uiRetryBaseDelayMs, 0, 30000, 1000),
      retryMaxDelayMs: bounded(raw.uiRetryMaxDelayMs, 0, 60000, 15000),
    });
  }

  /* Fixed safe copy per category. Nothing from the error object itself
   * is ever interpolated, so internal detail cannot leak. */
  var ERROR_COPY = Object.freeze({
    validation: {
      state: "error", title: "Verifique os dados enviados",
      message: "Alguns dados não foram aceitos. Revise e tente novamente.",
      retryable: false,
    },
    authentication: {
      state: "error", title: "Sessão não autenticada",
      message: "Sua sessão não está autenticada ou expirou. " +
        "Entre novamente para continuar.",
      retryable: false,
    },
    authorization: {
      state: "error", title: "Acesso não permitido",
      message: "Você está autenticado, mas não tem permissão para " +
        "este recurso.",
      retryable: false,
    },
    not_found: {
      state: "unavailable", title: "Recurso não encontrado",
      message: "O recurso solicitado não foi encontrado.",
      retryable: false,
    },
    rate_limited: {
      state: "error", title: "Muitas requisições",
      message: "Limite de requisições atingido. Aguarde um momento " +
        "e tente novamente.",
      retryable: true,
    },
    server: {
      state: "error", title: "Erro no servidor",
      message: "O servidor não conseguiu concluir a operação. " +
        "Tente novamente em instantes.",
      retryable: true,
    },
    network: {
      state: "unavailable", title: "Sem conexão com a API",
      message: "Não foi possível conectar. Verifique a conexão e " +
        "tente novamente.",
      retryable: true,
    },
    timeout: {
      state: "timeout", title: "Tempo esgotado",
      message: "A operação demorou mais que o esperado. " +
        "Você pode tentar novamente.",
      retryable: true,
    },
    cancelled: {
      state: "cancelled", title: "Operação cancelada",
      message: "A operação foi cancelada nesta interface.",
      retryable: true,
    },
    unavailable: {
      state: "unavailable", title: "Recurso indisponível",
      message: "Este recurso ainda não está disponível.",
      retryable: false,
    },
    contract: {
      state: "error", title: "Resposta inesperada",
      message: "A API respondeu fora do formato esperado. " +
        "Nenhum dado foi exibido.",
      retryable: true,
    },
    unknown: {
      state: "error", title: "Algo deu errado",
      message: "Não foi possível concluir a operação. Tente novamente.",
      retryable: true,
    },
  });

  function categoryForStatus(status) {
    if (status === 400 || status === 422) { return "validation"; }
    if (status === 401) { return "authentication"; }
    if (status === 403) { return "authorization"; }
    if (status === 404) { return "not_found"; }
    if (status === 408 || status === 504) { return "timeout"; }
    if (status === 429) { return "rate_limited"; }
    if (status >= 500 && status <= 599) { return "server"; }
    return "unknown";
  }

  /* API Client (#103) error kinds and codes, mapped onto categories. */
  var KIND_MAP = Object.freeze({
    validation: "validation", authentication: "authentication",
    authorization: "authorization", not_found: "not_found",
    conflict: "validation", rate_limit: "rate_limited",
    rate_limited: "rate_limited", timeout: "timeout",
    infrastructure: "server", network: "network",
    cancelled: "cancelled", canceled: "cancelled",
    contract: "contract", unavailable: "unavailable",
    server: "server", unknown: "unknown", unexpected: "unknown",
  });
  var CODE_MAP = Object.freeze({
    EXECUTIONS_LIST_UNSUPPORTED: "unavailable",
    UNSUPPORTED: "unavailable",
    TRANSPORT_UNAVAILABLE: "unavailable",
    REQUEST_TIMEOUT: "timeout", TIMEOUT: "timeout",
    REQUEST_CANCELLED: "cancelled", CANCELLED: "cancelled",
    ABORTED: "cancelled",
    NETWORK_ERROR: "network", NETWORK: "network",
  });

  /* Map any API-client/transport error to a safe descriptor. Only the
   * numeric status, a known kind/category/code and a correlation id
   * shaped like an opaque identifier are read; the original message,
   * detail and stack are never read or rendered. */
  function mapError(error) {
    var category = "unknown";
    var status = null;
    var correlationId = null;
    if (error && typeof error === "object") {
      if (Number.isInteger(error.status)) {
        status = error.status;
        category = categoryForStatus(status);
      }
      if (category === "unknown" &&
          typeof error.kind === "string" && KIND_MAP[error.kind]) {
        category = KIND_MAP[error.kind];
      } else if (category === "unknown" &&
          typeof error.category === "string" &&
          ERROR_COPY[error.category]) {
        category = error.category;
      } else if (category === "unknown" &&
          typeof error.code === "string" && CODE_MAP[error.code]) {
        category = CODE_MAP[error.code];
      } else if (category === "unknown" &&
          (error.name === "AbortError")) {
        category = "cancelled";
      } else if (category === "unknown" &&
          error.name === "TimeoutError") {
        category = "timeout";
      } else if (category === "unknown" &&
          error instanceof TypeError) {
        category = "network";
      }
      var raw = error.correlationId || error.correlation_id;
      if (typeof raw === "string" &&
          /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(raw)) {
        correlationId = raw;
      }
    }
    var copy = ERROR_COPY[category];
    return Object.freeze({
      category: category,
      state: copy.state,
      title: copy.title,
      message: copy.message,
      retryable: copy.retryable,
      status: status,
      correlationId: correlationId,
    });
  }

  /* Strip anything secret-shaped from a label a caller wants shown.
   * Returns null when nothing safe remains (fail closed). */
  function sanitizeLabel(value, maxLength) {
    if (typeof value !== "string") { return null; }
    var text = value.replace(/[\u0000-\u001f\u007f]/g, " ").trim();
    if (!text) { return null; }
    if (/(secret|password|passwd|token|api[_-]?key|credential|bearer\s|sk-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{8,}|\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b|traceback|at\s+\S+\s+\([^)]*:\d+:\d+\))/i
        .test(text)) {
      return null;
    }
    var limit = Number.isInteger(maxLength) && maxLength > 0
      ? maxLength : 280;
    return text.length > limit ? text.slice(0, limit) + "…" : text;
  }

  /* Bounded retry: attempts are capped, delay grows with backoff and
   * a ceiling, non-retryable categories never retry. No infinite
   * loops by construction. */
  function createRetryPolicy(options) {
    var opts = options || {};
    var maxAttempts = Number.isInteger(opts.maxAttempts)
      ? Math.min(Math.max(opts.maxAttempts, 1), 5) : 3;
    var baseDelayMs = Number.isInteger(opts.baseDelayMs)
      ? Math.min(Math.max(opts.baseDelayMs, 0), 30000) : 1000;
    var maxDelayMs = Number.isInteger(opts.maxDelayMs)
      ? Math.min(Math.max(opts.maxDelayMs, baseDelayMs), 60000) : 15000;
    return Object.freeze({
      maxAttempts: maxAttempts,
      baseDelayMs: baseDelayMs,
      maxDelayMs: maxDelayMs,
      delayFor: function (attempt) {
        var delay = baseDelayMs * Math.pow(2, Math.max(attempt - 1, 0));
        return Math.min(delay, maxDelayMs);
      },
      shouldRetry: function (descriptor, attempt) {
        return Boolean(descriptor && descriptor.retryable) &&
          attempt < maxAttempts;
      },
      feedbackFor: function (attempt) {
        return "Tentativa " + attempt + " de " + maxAttempts + ".";
      },
    });
  }

  /* Region controller: owns one region's state, data presence and
   * retry budget. Views render from getState(); they never invent
   * data, and partial data stays visible instead of an error screen. */
  function createRegion(options) {
    var opts = options || {};
    var policy = createRetryPolicy(opts.retry);
    var listeners = [];
    var current = {
      state: "idle", attempt: 0, maxAttempts: policy.maxAttempts,
      error: null, hasData: false, partial: false,
    };
    function emit() {
      var snapshot = Object.freeze(Object.assign({}, current));
      listeners.forEach(function (fn) { fn(snapshot); });
      return snapshot;
    }
    function move(to, patch) {
      if (!canTransition(current.state, to)) {
        throw new Error("transição de estado inválida: " +
          current.state + " -> " + to);
      }
      current = Object.assign({}, current, patch || {}, { state: to });
      return emit();
    }
    return Object.freeze({
      getState: function () {
        return Object.freeze(Object.assign({}, current));
      },
      subscribe: function (fn) {
        listeners.push(fn);
        return function () {
          listeners = listeners.filter(function (item) {
            return item !== fn;
          });
        };
      },
      startLoading: function () {
        return move("loading", { error: null });
      },
      succeed: function (hasData) {
        return move(hasData ? "success" : "empty",
          { error: null, hasData: Boolean(hasData), partial: false,
            attempt: 0 });
      },
      markPartial: function () {
        return move("partial", { partial: true, hasData: true });
      },
      markUnavailable: function (error) {
        return move("unavailable",
          { error: error ? mapError(error)
              : mapError({ code: "UNSUPPORTED" }),
            hasData: false, partial: false });
      },
      fail: function (error) {
        var descriptor = mapError(error);
        /* Partial data stays visible and labelled instead of being
         * replaced by a full error screen. */
        if (current.hasData && descriptor.state === "error") {
          return move("partial", { error: descriptor, partial: true });
        }
        return move(descriptor.state,
          { error: descriptor, partial: false });
      },
      /* Returns the delay before the next attempt, or null when the
       * budget/category forbids another try. The caller performs the
       * load again through the API Client; this layer does no I/O. */
      beginRetry: function () {
        if (current.error && !current.error.retryable) { return null; }
        var attempt = current.attempt + 1;
        if (attempt >= policy.maxAttempts &&
            !policy.shouldRetry(current.error, attempt)) {
          return null;
        }
        if (attempt > policy.maxAttempts) { return null; }
        move("retry", { attempt: attempt });
        return policy.delayFor(attempt);
      },
      canRetry: function () {
        return Boolean(current.error && current.error.retryable) &&
          current.attempt + 1 < policy.maxAttempts;
      },
      cancel: function () {
        return move("cancelled",
          { error: mapError({ code: "CANCELLED" }) });
      },
      reset: function () {
        current = { state: "idle", attempt: 0,
          maxAttempts: policy.maxAttempts, error: null,
          hasData: false, partial: false };
        return emit();
      },
    });
  }

  /* ---- Accessible DOM components (textContent only) ---------------- */
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text != null) { node.textContent = text; }
    return node;
  }
  function spinner(label) {
    var wrap = el("span", "ui-state-spinner-wrap");
    var mark = el("span", "ui-state-spinner");
    mark.setAttribute("aria-hidden", "true");
    wrap.appendChild(mark);
    wrap.appendChild(el("span", null, label || "Carregando…"));
    return wrap;
  }
  function skeleton(lines) {
    var wrap = el("div", "ui-state-skeleton");
    wrap.setAttribute("aria-hidden", "true");
    var count = Number.isInteger(lines)
      ? Math.min(Math.max(lines, 1), 8) : 3;
    for (var i = 0; i < count; i += 1) {
      wrap.appendChild(el("span", "ui-state-skeleton__line"));
    }
    return wrap;
  }
  function loadingComponent(options) {
    var opts = options || {};
    var box = el("div", "ui-state ui-state--loading");
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    box.setAttribute("aria-busy", "true");
    box.appendChild(spinner(opts.label));
    if (opts.skeleton !== false) {
      box.appendChild(skeleton(opts.lines));
    }
    return box;
  }
  function messageComponent(kind, title, message, options) {
    var opts = options || {};
    var box = el("div", "ui-state ui-state--" + kind);
    box.setAttribute("role",
      kind === "error" || kind === "timeout" ? "alert" : "status");
    if (kind !== "error" && kind !== "timeout") {
      box.setAttribute("aria-live", "polite");
    }
    box.appendChild(el("p", "ui-state__title", title));
    box.appendChild(el("p", "ui-state__message", message));
    if (opts.correlationId) {
      box.appendChild(el("p", "ui-state__meta",
        "Código de correlação: " + opts.correlationId));
    }
    if (typeof opts.onRetry === "function") {
      var button = el("button", "button ui-state__retry",
        opts.retryLabel || "Tentar novamente");
      button.type = "button";
      if (opts.retryDisabled) { button.disabled = true; }
      button.addEventListener("click", opts.onRetry);
      box.appendChild(button);
      if (opts.attempt && opts.maxAttempts) {
        box.appendChild(el("p", "ui-state__meta",
          "Tentativa " + opts.attempt + " de " +
          opts.maxAttempts + "."));
      }
    }
    return box;
  }
  function errorComponent(descriptor, options) {
    var d = descriptor && descriptor.title ? descriptor
      : mapError(descriptor);
    var opts = Object.assign({}, options || {},
      { correlationId: d.correlationId });
    if (!d.retryable) { delete opts.onRetry; }
    return messageComponent(
      d.state === "timeout" ? "timeout" : "error",
      d.title, d.message, opts);
  }
  function emptyComponent(options) {
    var opts = options || {};
    return messageComponent("empty",
      sanitizeLabel(opts.title) || "Nada por aqui ainda",
      sanitizeLabel(opts.message) ||
        "Nenhum dado foi retornado para esta consulta. " +
        "Isso não é um erro.", opts);
  }
  function partialComponent(options) {
    var opts = options || {};
    return messageComponent("partial",
      sanitizeLabel(opts.title) || "Dados parciais",
      sanitizeLabel(opts.message) ||
        "Parte dos dados não pôde ser carregada; o restante é o " +
        "que a API declarou.", opts);
  }
  function unavailableComponent(options) {
    var opts = options || {};
    return messageComponent("unavailable",
      sanitizeLabel(opts.title) || "Recurso indisponível",
      sanitizeLabel(opts.message) ||
        "Este recurso ainda não está disponível. Isso não " +
        "significa que esteja vazio.", opts);
  }
  function timeoutComponent(options) {
    var copy = ERROR_COPY.timeout;
    return messageComponent("timeout", copy.title, copy.message,
      options || {});
  }
  function cancelledComponent(options) {
    var copy = ERROR_COPY.cancelled;
    return messageComponent("cancelled", copy.title, copy.message,
      options || {});
  }
  function retryComponent(options) {
    var opts = options || {};
    return loadingComponent({
      label: opts.label || "Tentando novamente…",
      lines: opts.lines, skeleton: opts.skeleton,
    });
  }

  /* Render the right component for a region snapshot; success/idle
   * render nothing (the view owns its data). Retry feedback shows
   * the attempt budget and disables retry when it is exhausted or
   * the category is not retryable. */
  function renderState(snapshot, options) {
    var opts = Object.assign({}, options || {});
    if (!snapshot) { return null; }
    if (snapshot.error && !opts.title) {
      opts.title = snapshot.error.title;
      opts.message = snapshot.error.message;
      opts.correlationId = snapshot.error.correlationId;
    }
    if (typeof opts.onRetry === "function") {
      var retryable = !snapshot.error || snapshot.error.retryable;
      var exhausted = Number.isInteger(snapshot.attempt) &&
        Number.isInteger(snapshot.maxAttempts) &&
        snapshot.attempt >= snapshot.maxAttempts;
      if (!retryable || exhausted) { delete opts.onRetry; }
      opts.attempt = snapshot.attempt;
      opts.maxAttempts = snapshot.maxAttempts;
    }
    switch (snapshot.state) {
      case "loading":
        return loadingComponent({
          label: opts.loadingLabel, lines: opts.skeletonLines });
      case "retry":
        return retryComponent({ lines: opts.skeletonLines });
      case "empty": return emptyComponent(opts);
      case "partial": return partialComponent(opts);
      case "unavailable": return unavailableComponent(opts);
      case "timeout": return timeoutComponent(opts);
      case "cancelled": return cancelledComponent(opts);
      case "error": return errorComponent(snapshot.error, opts);
      default: return null;
    }
  }

  /* Global fallback: any uncaught UI failure becomes one safe
   * message. The original error event is deliberately not read. */
  function installGlobalErrorBoundary(onError) {
    if (typeof window === "undefined" ||
        typeof onError !== "function") {
      return false;
    }
    var descriptor = Object.freeze({
      category: "unknown", state: "error",
      title: "Algo deu errado na interface",
      message: "Recarregue a página; se persistir, avise o suporte " +
        "informando o horário.",
      retryable: true, status: null, correlationId: null,
    });
    window.addEventListener("error", function () {
      onError(descriptor);
    });
    window.addEventListener("unhandledrejection", function () {
      onError(descriptor);
    });
    return true;
  }

  return Object.freeze({
    UI_STATES: UI_STATES,
    TRANSITIONS: TRANSITIONS,
    INTEGRATION_SURFACES: INTEGRATION_SURFACES,
    ERROR_COPY: ERROR_COPY,
    canTransition: canTransition,
    mapViewState: mapViewState,
    validateConfig: validateConfig,
    categoryForStatus: categoryForStatus,
    mapError: mapError,
    sanitizeLabel: sanitizeLabel,
    createRetryPolicy: createRetryPolicy,
    createRegion: createRegion,
    spinner: spinner,
    skeleton: skeleton,
    loadingComponent: loadingComponent,
    errorComponent: errorComponent,
    emptyComponent: emptyComponent,
    partialComponent: partialComponent,
    unavailableComponent: unavailableComponent,
    retryComponent: retryComponent,
    timeoutComponent: timeoutComponent,
    cancelledComponent: cancelledComponent,
    renderState: renderState,
    installGlobalErrorBoundary: installGlobalErrorBoundary,
  });
});
