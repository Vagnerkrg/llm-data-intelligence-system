/* End-to-end cognitive user flow (#117).
   Vanilla, no build/deps (SaaS + on-premise offline). This layer
   only preserves context and decides navigation/recovery; it never
   fetches, never duplicates cognitive logic and never stores data
   in web storage. Views (#105-#116) and the API Client (#103)
   remain owners of data and communication; auth (#104) remains
   owner of session/authorization. No secret ever enters here:
   only opaque ids and a truncated in-memory query summary. */
(function (global) {
  "use strict";

  var VIEWS = ["query", "cognitive", "execution", "trace", "memory",
    "knowledge", "learning", "evolution", "history", "system-status"];
  var EXECUTION_VIEWS = ["cognitive", "execution", "trace", "memory",
    "knowledge", "learning", "evolution"];
  /* Exploration graph from the Cognitive Dashboard (#116). */
  var NAVIGATION = {
    query: ["cognitive", "execution", "history", "system-status"],
    cognitive: ["execution", "trace", "memory", "knowledge",
      "learning", "evolution", "history", "system-status", "query"],
    execution: ["cognitive", "trace", "memory", "knowledge",
      "learning", "evolution", "history"],
    trace: ["cognitive", "execution", "memory", "knowledge",
      "learning", "evolution"],
    memory: ["cognitive", "execution", "trace", "knowledge"],
    knowledge: ["cognitive", "execution", "trace", "memory"],
    learning: ["cognitive", "execution", "trace", "evolution"],
    evolution: ["cognitive", "execution", "trace", "learning"],
    history: ["cognitive", "execution", "trace", "query"],
    "system-status": ["query", "cognitive", "history"],
  };
  var TERMINAL = ["succeeded", "completed", "failed", "cancelled",
    "timeout", "timed_out"];
  var SECRET_LIKE = /(api[_-]?key|secret|password|token|credential|bearer\s|sk-[a-z0-9])/i;
  var EMAIL_LIKE = /[^\s@]+@[^\s@]+\.[^\s@]+/;

  function cleanId(value) {
    if (typeof value !== "string") { return null; }
    var trimmed = value.trim();
    if (!trimmed || trimmed.length > 200 ||
        /[\s<>"']/.test(trimmed) || SECRET_LIKE.test(trimmed)) {
      return null;
    }
    return trimmed;
  }

  function routeFor(view, executionId) {
    if (VIEWS.indexOf(view) < 0) { return "#/query"; }
    var id = cleanId(executionId);
    if (EXECUTION_VIEWS.indexOf(view) >= 0 && id) {
      return "#/" + view + "/" + encodeURIComponent(id);
    }
    return "#/" + view;
  }

  /* Direct route access / browser refresh: the hash alone must be
     enough to recover view + execution context. */
  function parseRoute(hash) {
    var raw = typeof hash === "string" ? hash.replace(/^#\/?/, "") : "";
    var parts = raw.split("/").filter(Boolean);
    var view = parts[0] || "query";
    if (VIEWS.indexOf(view) < 0 &&
        ["login", "unauthorized", "forbidden"].indexOf(view) < 0) {
      return { view: "not-found", executionId: null };
    }
    var id = null;
    if (parts[1]) {
      try { id = cleanId(decodeURIComponent(parts[1])); }
      catch (e) { id = null; }
    }
    return { view: view, executionId: id };
  }

  function lifecycleState(status) {
    var s = typeof status === "string" ? status.toLowerCase() : "";
    if (["succeeded", "completed", "success"].indexOf(s) >= 0) {
      return "completed";
    }
    if (["running", "queued", "created", "pending", "processing"]
        .indexOf(s) >= 0) { return "running"; }
    if (s === "failed" || s === "error" || s === "cancelled") {
      return "failed";
    }
    if (s === "timeout" || s === "timed_out") { return "timeout"; }
    if (s === "unavailable") { return "unavailable"; }
    return "unknown"; /* never guess a state */
  }

  function shouldPoll(status, attempts, maxAttempts) {
    return lifecycleState(status) === "running" &&
      attempts < maxAttempts;
  }

  /* Recovery decision: authentication != authorization; retry is
     bounded and never offered for 401/403/404/validation. */
  function recoveryDecision(error, attempts, maxAttempts) {
    var status = error && error.status;
    var kind = error && error.kind;
    if (status === 401 || kind === "unauthorized") {
      return { action: "login", retryable: false,
        message: "Sessão expirada. Entre novamente para continuar." };
    }
    if (status === 403 || kind === "forbidden") {
      return { action: "forbidden", retryable: false,
        message: "Você não tem permissão para este recurso." };
    }
    if (status === 404 || kind === "not_found") {
      return { action: "unavailable", retryable: false,
        message: "Execução não encontrada." };
    }
    if (status === 400 || status === 422 || kind === "validation") {
      return { action: "correct_input", retryable: false,
        message: "Verifique os dados informados e tente novamente." };
    }
    if (kind === "timeout") {
      return { action: attempts < maxAttempts ? "retry" : "reload",
        retryable: attempts < maxAttempts,
        message: "A solicitação demorou demais." };
    }
    if (kind === "unavailable" || status === 429 ||
        (status >= 500 && status <= 599) || kind === "network") {
      return { action: attempts < maxAttempts ? "retry" : "reload",
        retryable: attempts < maxAttempts,
        message: "Serviço indisponível no momento." };
    }
    if (kind === "cancelled") {
      return { action: "none", retryable: false,
        message: "Operação cancelada." };
    }
    return { action: "reload", retryable: false,
      message: "Algo deu errado. Recarregue a execução." };
  }

  function sanitizeText(value, maxLength) {
    if (typeof value !== "string") { return null; }
    if (SECRET_LIKE.test(value) || EMAIL_LIKE.test(value)) {
      return null; /* dropped, never rendered */
    }
    var text = value.trim();
    if (!text) { return null; }
    return text.length > maxLength
      ? text.slice(0, maxLength) + "…" : text;
  }

  function createFlowController(options) {
    var opts = options || {};
    var maxRetry = Number.isInteger(opts.maxRetryAttempts)
      ? Math.max(0, Math.min(10, opts.maxRetryAttempts)) : 3;
    var queryMax = Number.isInteger(opts.queryContextMaxLength)
      ? Math.max(40, Math.min(2000, opts.queryContextMaxLength)) : 280;
    var state = {
      view: "query", executionId: null, correlationId: null,
      querySummary: null, finalAnswer: null, lifecycle: "unknown",
      returnTo: null, interruption: null, retryAttempts: 0,
      history: [], /* in-memory route trail for back/forward checks */
    };

    function snapshot() {
      return {
        view: state.view, executionId: state.executionId,
        correlationId: state.correlationId,
        querySummary: state.querySummary,
        finalAnswer: state.finalAnswer, lifecycle: state.lifecycle,
        returnTo: state.returnTo, interruption: state.interruption,
        retryAttempts: state.retryAttempts,
        history: state.history.slice(),
        links: links(),
      };
    }
    function links() {
      var out = {};
      (NAVIGATION[state.view] || []).forEach(function (view) {
        out[view] = routeFor(view, state.executionId);
      });
      return out;
    }
    return {
      getState: snapshot,
      links: links,
      /* Query -> execution: capture ids + truncated query summary. */
      startExecution: function (input) {
        var data = input || {};
        state.executionId = cleanId(data.executionId);
        state.correlationId = cleanId(data.correlationId);
        state.querySummary = sanitizeText(data.query, queryMax);
        state.finalAnswer = null;
        state.lifecycle = "running";
        state.retryAttempts = 0;
        state.view = "cognitive";
        return routeFor("cognitive", state.executionId);
      },
      /* Route entry incl. refresh/direct access/back/forward: the
         execution id in the hash wins; otherwise preserved context. */
      enterRoute: function (view, executionId) {
        var id = cleanId(executionId);
        if (id) { state.executionId = id; }
        if (VIEWS.indexOf(view) >= 0) { state.view = view; }
        var entry = routeFor(state.view, state.executionId);
        if (state.history[state.history.length - 1] !== entry) {
          state.history.push(entry);
          if (state.history.length > 50) { state.history.shift(); }
        }
        return snapshot();
      },
      recoverFromHash: function (hash) {
        var parsed = parseRoute(hash);
        if (parsed.view === "not-found") { return snapshot(); }
        return this.enterRoute(parsed.view, parsed.executionId);
      },
      /* Context bundle propagated to trace/memory/knowledge/
         learning/evolution: opaque ids only, nothing sensitive. */
      contextFor: function (view) {
        return {
          view: view, executionId: state.executionId,
          correlationId: state.correlationId,
          route: routeFor(view, state.executionId),
        };
      },
      noteLifecycle: function (status, finalAnswer) {
        state.lifecycle = lifecycleState(status);
        var answer = sanitizeText(finalAnswer, 20000);
        if (answer) { state.finalAnswer = answer; }
        if (TERMINAL.indexOf(String(status).toLowerCase()) >= 0) {
          state.retryAttempts = 0;
        }
        return snapshot();
      },
      noteInterruption: function (kind, view, executionId) {
        state.interruption = kind === "authorization"
          ? "authorization" : "authentication";
        var id = cleanId(executionId) || state.executionId;
        state.returnTo = state.interruption === "authentication"
          ? routeFor(view, id) : null; /* resume only after login */
        return snapshot();
      },
      resumeAfterLogin: function () {
        var target = state.returnTo || routeFor("query");
        state.returnTo = null;
        state.interruption = null;
        return target;
      },
      recovery: function (error) {
        var decision = recoveryDecision(
          error, state.retryAttempts, maxRetry);
        if (decision.action === "retry") { state.retryAttempts += 1; }
        return decision;
      },
      resetRetry: function () { state.retryAttempts = 0; },
      shouldPoll: function (status, attempts, maxAttempts) {
        return shouldPoll(status, attempts, maxAttempts);
      },
    };
  }

  var api = {
    VIEWS: VIEWS, NAVIGATION: NAVIGATION, routeFor: routeFor,
    parseRoute: parseRoute, lifecycleState: lifecycleState,
    shouldPoll: shouldPoll, recoveryDecision: recoveryDecision,
    createFlowController: createFlowController,
  };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  global.LlmE2eFlow = api;
})(typeof window !== "undefined" ? window : globalThis);
