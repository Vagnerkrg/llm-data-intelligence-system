/* Application Shell (#102) + Authentication & Authorization UI (#104)
 * + Query Interface (#105) + Execution Dashboard (#106)
 * + Cognitive Trace Visualization (#107)
 * + Memory & Knowledge Views (#108)
 * + Learning & Evolution Views (#109)
 * + Execution History (#110) + Error & Loading States (#111)
 * + Observability & System Status Dashboard (#114)
 * + UI Performance & Telemetry (#115)
 * + Cognitive Dashboard (#116)
 * + End-to-End Cognitive User Flow (#117).
 *
 * Vanilla, dependency-free shell over the architecture from issue #101.
 * Works offline on-premise and as a static SaaS frontend. The shell only
 * consumes public API contracts through the API Client Layer (#103); it
 * never touches the database or backend internals, and no secret may ever
 * be embedded here or in frontend configuration.
 */
"use strict";

/* ---------- Frontend / environment configuration (externalized) ------- */

var SECRET_KEY_PATTERN = /(secret|password|passwd|token|api[_-]?key|credential|private)/i;
var ENVIRONMENTS = ["development", "testing", "staging", "production"];

var DEFAULT_CONFIG = {
  appName: "LLM Data Intelligence System",
  environment: "development",
  // Relative by default so the same build works on-premise and in SaaS.
  apiBaseUrl: "/api/v1",
  apiTimeoutMs: 30000,
  apiRetryMaxAttempts: 3,
  // session (httpOnly cookie, default) | api-key (memory only) | oidc
  authMode: "session",
  // Query Interface (#105) UI-side guardrails; backend stays
  // authoritative for the real query limit.
  queryMaxLength: 4000,
  queryRecentLimit: 5,
  // Execution Dashboard (#106): bounded polling only while the
  // backend declares a non-terminal execution status.
  executionPollIntervalMs: 3000,
  executionPollMaxAttempts: 40,
  // Cognitive Trace (#107): bounded incremental polling while the
  // backend declares a non-terminal status; rendered-event cap for
  // very large traces (truncation is declared, never hidden).
  tracePollIntervalMs: 3000,
  tracePollMaxAttempts: 40,
  traceMaxEvents: 500,
  // Memory & Knowledge (#108): display guardrails only.
  retrievalPageSize: 10,
  retrievalMaxItems: 200,
  retrievalContentMaxLength: 4000,
  retrievalPreviewLength: 280,
  // Learning & Evolution (#109): display guardrails only.
  learningEvolutionMaxEvents: 200,
  learningEvolutionContentMaxLength: 4000,
  // Execution History (#110): display guardrails; query/date filters
  // stay off until the backend contract declares support.
  historyPageSize: 10,
  historySummaryMaxLength: 280,
  historySupportsDateFilter: false,
  historySupportsQuerySearch: false,
  // Error & Loading States (#111): bounded manual retry only; the
  // API Client keeps its own bounded transport retries (#103).
  uiRetryMaxAttempts: 3,
  uiRetryBaseDelayMs: 1000,
  uiRetryMaxDelayMs: 15000,
  // System Status (#114): bounded automatic refresh (min 10s).
  systemStatusAutoRefresh: true,
  systemStatusRefreshIntervalMs: 30000,
  systemStatusRefreshMaxAttempts: 20,
  systemStatusDetailMaxLength: 500,
  systemStatusMaxComponents: 50,
  // UI Performance & Telemetry (#115): disabled unless explicitly
  // enabled; no transport or endpoint is invented by the shell.
  telemetryEnabled: false,
  telemetrySampleRate: 1,
  telemetryBatchSize: 20,
  telemetryMaxQueue: 200,
  telemetrySlowRequestMs: 2000,
  telemetrySlowPageMs: 3000,
  // Cognitive Dashboard (#116): bounded automatic updates only
  // while the backend declares a non-terminal execution status.
  cognitivePollIntervalMs: 3000,
  cognitivePollMaxAttempts: 40,
  cognitiveAnswerMaxLength: 20000,
  cognitiveSummaryMaxLength: 500,
  cognitiveMaxTransitions: 50,
  cognitiveMaxMetrics: 24,
  flowMaxRetryAttempts: 3,
  flowQueryContextMaxLength: 280,
};

function validateConfig(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error("configuração inválida");
  }
  Object.keys(raw).forEach(function (key) {
    if (SECRET_KEY_PATTERN.test(key)) {
      // Never echo the value; a secret in frontend config is a hard stop.
      throw new Error("configuração do frontend não pode conter segredos");
    }
  });
  var config = {
    appName: typeof raw.appName === "string" && raw.appName.trim()
      ? raw.appName.trim() : DEFAULT_CONFIG.appName,
    environment: ENVIRONMENTS.indexOf(raw.environment) >= 0
      ? raw.environment : DEFAULT_CONFIG.environment,
    apiBaseUrl: DEFAULT_CONFIG.apiBaseUrl,
    apiTimeoutMs: Number.isInteger(raw.apiTimeoutMs) &&
      raw.apiTimeoutMs >= 100 && raw.apiTimeoutMs <= 120000
      ? raw.apiTimeoutMs : DEFAULT_CONFIG.apiTimeoutMs,
    apiRetryMaxAttempts: Number.isInteger(raw.apiRetryMaxAttempts) &&
      raw.apiRetryMaxAttempts >= 1 && raw.apiRetryMaxAttempts <= 4
      ? raw.apiRetryMaxAttempts : DEFAULT_CONFIG.apiRetryMaxAttempts,
    authMode: ["session", "api-key", "oidc"].indexOf(raw.authMode) >= 0
      ? raw.authMode : DEFAULT_CONFIG.authMode,
    queryMaxLength: Number.isInteger(raw.queryMaxLength) &&
      raw.queryMaxLength >= 100 && raw.queryMaxLength <= 20000
      ? raw.queryMaxLength : DEFAULT_CONFIG.queryMaxLength,
    queryRecentLimit: Number.isInteger(raw.queryRecentLimit) &&
      raw.queryRecentLimit >= 0 && raw.queryRecentLimit <= 20
      ? raw.queryRecentLimit : DEFAULT_CONFIG.queryRecentLimit,
    executionPollIntervalMs:
      Number.isInteger(raw.executionPollIntervalMs) &&
      raw.executionPollIntervalMs >= 1000 &&
      raw.executionPollIntervalMs <= 60000
        ? raw.executionPollIntervalMs
        : DEFAULT_CONFIG.executionPollIntervalMs,
    executionPollMaxAttempts:
      Number.isInteger(raw.executionPollMaxAttempts) &&
      raw.executionPollMaxAttempts >= 0 &&
      raw.executionPollMaxAttempts <= 300
        ? raw.executionPollMaxAttempts
        : DEFAULT_CONFIG.executionPollMaxAttempts,
    tracePollIntervalMs:
      Number.isInteger(raw.tracePollIntervalMs) &&
      raw.tracePollIntervalMs >= 1000 &&
      raw.tracePollIntervalMs <= 60000
        ? raw.tracePollIntervalMs
        : DEFAULT_CONFIG.tracePollIntervalMs,
    tracePollMaxAttempts:
      Number.isInteger(raw.tracePollMaxAttempts) &&
      raw.tracePollMaxAttempts >= 0 &&
      raw.tracePollMaxAttempts <= 300
        ? raw.tracePollMaxAttempts
        : DEFAULT_CONFIG.tracePollMaxAttempts,
    traceMaxEvents:
      Number.isInteger(raw.traceMaxEvents) &&
      raw.traceMaxEvents >= 10 && raw.traceMaxEvents <= 5000
        ? raw.traceMaxEvents : DEFAULT_CONFIG.traceMaxEvents,
    retrievalPageSize:
      Number.isInteger(raw.retrievalPageSize) &&
      raw.retrievalPageSize >= 1 && raw.retrievalPageSize <= 50
        ? raw.retrievalPageSize : DEFAULT_CONFIG.retrievalPageSize,
    retrievalMaxItems:
      Number.isInteger(raw.retrievalMaxItems) &&
      raw.retrievalMaxItems >= 1 && raw.retrievalMaxItems <= 1000
        ? raw.retrievalMaxItems : DEFAULT_CONFIG.retrievalMaxItems,
    retrievalContentMaxLength:
      Number.isInteger(raw.retrievalContentMaxLength) &&
      raw.retrievalContentMaxLength >= 200 &&
      raw.retrievalContentMaxLength <= 20000
        ? raw.retrievalContentMaxLength
        : DEFAULT_CONFIG.retrievalContentMaxLength,
    retrievalPreviewLength:
      Number.isInteger(raw.retrievalPreviewLength) &&
      raw.retrievalPreviewLength >= 80 &&
      raw.retrievalPreviewLength <= 1000
        ? raw.retrievalPreviewLength
        : DEFAULT_CONFIG.retrievalPreviewLength,
    learningEvolutionMaxEvents:
      Number.isInteger(raw.learningEvolutionMaxEvents) &&
      raw.learningEvolutionMaxEvents >= 1 &&
      raw.learningEvolutionMaxEvents <= 1000
        ? raw.learningEvolutionMaxEvents
        : DEFAULT_CONFIG.learningEvolutionMaxEvents,
    learningEvolutionContentMaxLength:
      Number.isInteger(raw.learningEvolutionContentMaxLength) &&
      raw.learningEvolutionContentMaxLength >= 200 &&
      raw.learningEvolutionContentMaxLength <= 20000
        ? raw.learningEvolutionContentMaxLength
        : DEFAULT_CONFIG.learningEvolutionContentMaxLength,
    historyPageSize:
      Number.isInteger(raw.historyPageSize) &&
      raw.historyPageSize >= 1 && raw.historyPageSize <= 50
        ? raw.historyPageSize : DEFAULT_CONFIG.historyPageSize,
    historySummaryMaxLength:
      Number.isInteger(raw.historySummaryMaxLength) &&
      raw.historySummaryMaxLength >= 40 &&
      raw.historySummaryMaxLength <= 2000
        ? raw.historySummaryMaxLength
        : DEFAULT_CONFIG.historySummaryMaxLength,
    historySupportsDateFilter:
      raw.historySupportsDateFilter === true,
    historySupportsQuerySearch:
      raw.historySupportsQuerySearch === true,
    uiRetryMaxAttempts:
      Number.isInteger(raw.uiRetryMaxAttempts) &&
      raw.uiRetryMaxAttempts >= 1 && raw.uiRetryMaxAttempts <= 5
        ? raw.uiRetryMaxAttempts : DEFAULT_CONFIG.uiRetryMaxAttempts,
    uiRetryBaseDelayMs:
      Number.isInteger(raw.uiRetryBaseDelayMs) &&
      raw.uiRetryBaseDelayMs >= 0 && raw.uiRetryBaseDelayMs <= 30000
        ? raw.uiRetryBaseDelayMs : DEFAULT_CONFIG.uiRetryBaseDelayMs,
    uiRetryMaxDelayMs:
      Number.isInteger(raw.uiRetryMaxDelayMs) &&
      raw.uiRetryMaxDelayMs >= 0 && raw.uiRetryMaxDelayMs <= 60000
        ? raw.uiRetryMaxDelayMs : DEFAULT_CONFIG.uiRetryMaxDelayMs,
    systemStatusAutoRefresh: raw.systemStatusAutoRefresh !== false,
    systemStatusRefreshIntervalMs:
      Number.isInteger(raw.systemStatusRefreshIntervalMs) &&
      raw.systemStatusRefreshIntervalMs >= 10000 &&
      raw.systemStatusRefreshIntervalMs <= 300000
        ? raw.systemStatusRefreshIntervalMs
        : DEFAULT_CONFIG.systemStatusRefreshIntervalMs,
    systemStatusRefreshMaxAttempts:
      Number.isInteger(raw.systemStatusRefreshMaxAttempts) &&
      raw.systemStatusRefreshMaxAttempts >= 0 &&
      raw.systemStatusRefreshMaxAttempts <= 120
        ? raw.systemStatusRefreshMaxAttempts
        : DEFAULT_CONFIG.systemStatusRefreshMaxAttempts,
    systemStatusDetailMaxLength:
      Number.isInteger(raw.systemStatusDetailMaxLength) &&
      raw.systemStatusDetailMaxLength >= 80 &&
      raw.systemStatusDetailMaxLength <= 2000
        ? raw.systemStatusDetailMaxLength
        : DEFAULT_CONFIG.systemStatusDetailMaxLength,
    systemStatusMaxComponents:
      Number.isInteger(raw.systemStatusMaxComponents) &&
      raw.systemStatusMaxComponents >= 1 &&
      raw.systemStatusMaxComponents <= 100
        ? raw.systemStatusMaxComponents
        : DEFAULT_CONFIG.systemStatusMaxComponents,
    telemetryEnabled: raw.telemetryEnabled === true,
    telemetrySampleRate:
      typeof raw.telemetrySampleRate === "number" &&
      raw.telemetrySampleRate >= 0 && raw.telemetrySampleRate <= 1
        ? raw.telemetrySampleRate : DEFAULT_CONFIG.telemetrySampleRate,
    telemetryBatchSize:
      Number.isInteger(raw.telemetryBatchSize) &&
      raw.telemetryBatchSize >= 1 && raw.telemetryBatchSize <= 100
        ? raw.telemetryBatchSize : DEFAULT_CONFIG.telemetryBatchSize,
    telemetryMaxQueue:
      Number.isInteger(raw.telemetryMaxQueue) &&
      raw.telemetryMaxQueue >= 10 && raw.telemetryMaxQueue <= 1000
        ? raw.telemetryMaxQueue : DEFAULT_CONFIG.telemetryMaxQueue,
    telemetrySlowRequestMs:
      Number.isInteger(raw.telemetrySlowRequestMs) &&
      raw.telemetrySlowRequestMs >= 100 &&
      raw.telemetrySlowRequestMs <= 60000
        ? raw.telemetrySlowRequestMs
        : DEFAULT_CONFIG.telemetrySlowRequestMs,
    telemetrySlowPageMs:
      Number.isInteger(raw.telemetrySlowPageMs) &&
      raw.telemetrySlowPageMs >= 100 && raw.telemetrySlowPageMs <= 60000
        ? raw.telemetrySlowPageMs : DEFAULT_CONFIG.telemetrySlowPageMs,
    cognitivePollIntervalMs:
      Number.isInteger(raw.cognitivePollIntervalMs) &&
      raw.cognitivePollIntervalMs >= 1000 &&
      raw.cognitivePollIntervalMs <= 60000
        ? raw.cognitivePollIntervalMs
        : DEFAULT_CONFIG.cognitivePollIntervalMs,
    cognitivePollMaxAttempts:
      Number.isInteger(raw.cognitivePollMaxAttempts) &&
      raw.cognitivePollMaxAttempts >= 0 &&
      raw.cognitivePollMaxAttempts <= 300
        ? raw.cognitivePollMaxAttempts
        : DEFAULT_CONFIG.cognitivePollMaxAttempts,
    cognitiveAnswerMaxLength:
      Number.isInteger(raw.cognitiveAnswerMaxLength) &&
      raw.cognitiveAnswerMaxLength >= 200 &&
      raw.cognitiveAnswerMaxLength <= 50000
        ? raw.cognitiveAnswerMaxLength
        : DEFAULT_CONFIG.cognitiveAnswerMaxLength,
    cognitiveSummaryMaxLength:
      Number.isInteger(raw.cognitiveSummaryMaxLength) &&
      raw.cognitiveSummaryMaxLength >= 80 &&
      raw.cognitiveSummaryMaxLength <= 2000
        ? raw.cognitiveSummaryMaxLength
        : DEFAULT_CONFIG.cognitiveSummaryMaxLength,
    cognitiveMaxTransitions:
      Number.isInteger(raw.cognitiveMaxTransitions) &&
      raw.cognitiveMaxTransitions >= 1 &&
      raw.cognitiveMaxTransitions <= 200
        ? raw.cognitiveMaxTransitions
        : DEFAULT_CONFIG.cognitiveMaxTransitions,
    cognitiveMaxMetrics:
      Number.isInteger(raw.cognitiveMaxMetrics) &&
      raw.cognitiveMaxMetrics >= 1 &&
      raw.cognitiveMaxMetrics <= 100
        ? raw.cognitiveMaxMetrics
        : DEFAULT_CONFIG.cognitiveMaxMetrics,
    flowMaxRetryAttempts:
      Number.isInteger(raw.flowMaxRetryAttempts) &&
      raw.flowMaxRetryAttempts >= 0 &&
      raw.flowMaxRetryAttempts <= 10
        ? raw.flowMaxRetryAttempts
        : DEFAULT_CONFIG.flowMaxRetryAttempts,
    flowQueryContextMaxLength:
      Number.isInteger(raw.flowQueryContextMaxLength) &&
      raw.flowQueryContextMaxLength >= 40 &&
      raw.flowQueryContextMaxLength <= 2000
        ? raw.flowQueryContextMaxLength
        : DEFAULT_CONFIG.flowQueryContextMaxLength,
  };
  if (typeof raw.apiBaseUrl === "string" && raw.apiBaseUrl.trim()) {
    var url = raw.apiBaseUrl.trim();
    var isRelative = url.charAt(0) === "/" && url.charAt(1) !== "/";
    var isHttps = url.indexOf("https://") === 0;
    if (!isRelative && !isHttps) {
      throw new Error("apiBaseUrl deve ser relativo ou https");
    }
    if (url.indexOf("@") >= 0) {
      throw new Error("apiBaseUrl não pode conter credenciais");
    }
    config.apiBaseUrl = url.replace(/\/+$/, "");
  }
  return config;
}

function loadConfig() {
  // Synchronous override injected by the host page/server, if any.
  if (typeof window !== "undefined" && window.__APP_CONFIG__) {
    return Promise.resolve(validateConfig(window.__APP_CONFIG__));
  }
  // Externalized config file; absence is normal (defaults apply).
  return fetch("config.json", { credentials: "same-origin" })
    .then(function (response) {
      if (!response.ok) { return DEFAULT_CONFIG; }
      return response.json().then(validateConfig);
    })
    .catch(function () { return DEFAULT_CONFIG; });
}

/* ---------- Routes and page placeholders ------------------------------ */
/* Static templates only: no user/API data is interpolated into HTML.
   Future pages render data with textContent or escaped helpers. */

var ROUTES = {
  "query": {
    title: "Consulta",
    heading: "Consulta",
    body: "Faça uma pergunta em linguagem natural sobre os seus dados.",
  },
  "execution": {
    title: "Execução",
    heading: "Execução",
    body: "Acompanhe o estado, o pipeline cognitivo e o resultado " +
      "declarados pela API para esta execução.",
  },
  "trace": {
    title: "Trace cognitivo",
    heading: "Trace cognitivo",
    body: "Etapas cognitivas e eventos desta execução na ordem " +
      "declarada pelo backend. Nenhum dado é inventado pela " +
      "interface.",
  },
  "memory": {
    title: "Memória",
    heading: "Memória",
    body: "Memórias recuperadas para esta execução, somente com " +
      "dados declarados pela API. Nenhum dado é inventado.",
  },
  "knowledge": {
    title: "Conhecimento",
    heading: "Conhecimento",
    body: "Fontes de conhecimento recuperadas para esta execução, " +
      "somente com dados declarados pela API.",
  },
  "learning": {
    title: "Aprendizado",
    heading: "Aprendizado",
    body: "Sinais e resultados de aprendizado desta execução, " +
      "somente com dados declarados pela API. Nenhum sinal é " +
      "fabricado.",
  },
  "evolution": {
    title: "Evolução",
    heading: "Evolução",
    body: "Decisões e adaptações de evolução desta execução, " +
      "como fornecidas pelo backend. Risco e resultado nunca são " +
      "inferidos.",
  },
  "history": {
    title: "Histórico",
    heading: "Histórico",
    body: "Execuções anteriores declaradas pela API, com filtros, " +
      "ordenação e paginação do backend. Nenhum histórico é " +
      "inventado quando o contrato não publica a listagem.",
  },
  "login": {
    title: "Entrar",
    heading: "Entrar",
    body: "Autentique-se para acessar Consulta, Execução e Histórico.",
  },
  "unauthorized": {
    title: "Sessão não autenticada",
    heading: "Sessão não autenticada",
    body: "Sua sessão não está autenticada ou expirou. Entre novamente " +
      "para continuar.",
  },
  "forbidden": {
    title: "Acesso não permitido",
    heading: "Acesso não permitido",
    body: "Você está autenticado, mas não tem permissão para este " +
      "recurso. Se precisar de acesso, fale com o administrador.",
  },
  "cognitive": {
    title: "Dashboard cognitivo",
    heading: "Dashboard cognitivo",
    body: "Visão consolidada do estado cognitivo, da execução, " +
      "da avaliação, do aprendizado e da evolução desta execução, " +
      "somente com dados declarados pela API.",
  },
  "system-status": {
    title: "Status do sistema",
    heading: "Status do sistema",
    body: "Saúde da API e dos componentes do sistema. Placeholder do " +
      "Application Shell; nenhum estado é inventado sem a API.",
  },
};
var DEFAULT_ROUTE = "query";

function resolveRoute(hash) {
  var parts = String(hash || "").replace(/^#\/?/, "").split(/[/?]/);
  var name = parts[0];
  if (!name) { return { name: DEFAULT_ROUTE, fallback: true }; }
  if (Object.prototype.hasOwnProperty.call(ROUTES, name)) {
    /* Optional segment (e.g. #/execution/<execution_id>) is kept as
       a plain identifier; it is rendered with textContent only. */
    var param = parts[1] ? decodeURIComponent(parts[1]) : null;
    return { name: name, fallback: false, param: param };
  }
  return { name: "not-found", fallback: false, requested: name };
}

/* ---------- Predictable global state ---------------------------------- */

var state = {
  config: DEFAULT_CONFIG,
  route: null,
  loading: false,
  error: null,
  notification: null,
  navOpen: false,
  apiClient: null,
  auth: null,
  authState: null,
  query: null,
  queryState: null,
  executionId: null,
  executionDashboard: null,
  executionDashboardState: null,
  traceView: null,
  traceViewState: null,
  memoryView: null,
  memoryViewState: null,
  knowledgeView: null,
  knowledgeViewState: null,
  learningView: null,
  learningViewState: null,
  evolutionView: null,
  evolutionViewState: null,
  historyView: null,
  historyViewState: null,
  systemStatusView: null,
  systemStatusViewState: null,
  uiStates: null,
  uiStateSnapshot: null,
  telemetry: null,
  cognitiveDashboard: null,
  cognitiveDashboardState: null,
  flow: null,
  flowState: null,
};

function setLoading(isLoading) {
  state.loading = Boolean(isLoading);
  var el = document.getElementById("global-loading");
  if (el) { el.hidden = !state.loading; }
}

function setGlobalStatus(kind, text) {
  var indicator = document.getElementById("global-status-indicator");
  var label = document.getElementById("global-status-text");
  if (indicator) {
    indicator.className = "status-indicator status-indicator--" + kind;
  }
  if (label) { label.textContent = text; }
}

function showAlert(kind, message) {
  // kind: "error" | "notification". Text only — never HTML injection.
  var box = document.getElementById("global-" + kind);
  var text = document.getElementById("global-" + kind + "-text");
  if (!box || !text) { return; }
  text.textContent = String(message || "");
  box.hidden = !message;
  if (kind === "error") { state.error = message || null; }
  else { state.notification = message || null; }
}

function setNavOpen(open) {
  state.navOpen = Boolean(open);
  var nav = document.getElementById("primary-navigation");
  var toggle = document.getElementById("nav-toggle");
  if (nav) { nav.setAttribute("data-open", String(state.navOpen)); }
  if (toggle) { toggle.setAttribute("aria-expanded", String(state.navOpen)); }
}

/* ---------- Error & Loading States (#111) ----------------------------- */
/* One explicit state model for every async region. The shell owns a
   global region, maps API-client errors through the layer's fixed
   safe copy (never the raw backend message) and installs its global
   error boundary. Views keep rendering their declared states; their
   state names map onto this model via mapViewState. */

function createUiStatesLayer(config) {
  if (typeof window === "undefined" || !window.LlmStates) {
    return null;
  }
  var region = window.LlmStates.createRegion({
    retry: {
      maxAttempts: config.uiRetryMaxAttempts,
      baseDelayMs: config.uiRetryBaseDelayMs,
      maxDelayMs: config.uiRetryMaxDelayMs,
    },
  });
  region.subscribe(function (snapshot) {
    state.uiStateSnapshot = snapshot;
  });
  return region;
}

function mapUiError(error) {
  if (typeof window !== "undefined" && window.LlmStates) {
    return window.LlmStates.mapError(error);
  }
  return null;
}

function noteUiError(error) {
  var descriptor = mapUiError(error);
  if (state.uiStates && descriptor) {
    try {
      if (state.uiStates.getState().state !== "loading") {
        state.uiStates.startLoading();
      }
      state.uiStates.fail(error);
    } catch (ignored) {
      /* Invalid transition: keep the last explicit state. */
    }
  }
  return descriptor;
}

function renderUiState(snapshot, options) {
  if (typeof window === "undefined" || !window.LlmStates) {
    return null;
  }
  return window.LlmStates.renderState(snapshot, options);
}

function uiStateForView(viewState) {
  if (typeof window !== "undefined" && window.LlmStates) {
    return window.LlmStates.mapViewState(viewState);
  }
  return "error";
}

/* ---------- API Client integration (#103) ------------------------------ */
/* Components/pages use state.apiClient; they never call fetch directly.
   Authentication is session-based (same-origin cookie) in this shell, so
   no credential is created, stored or rendered here. Authorization state
   stays unknown until a future auth issue supplies it; backend remains
   authoritative and 401/403 are mapped by the client. */

function createAuthManager(config) {
  if (typeof window === "undefined" || !window.LlmAuth) {
    return null;
  }
  /* No provider is invented here: session/oidc providers are injected
     by the host deployment (window.__AUTH_PROVIDER__) when the
     backend publishes its session endpoints. Without one, the UI is
     honestly unauthenticated and protected routes go to login. */
  return window.LlmAuth.createAuthManager({
    config: { mode: config.authMode },
    provider: window.__AUTH_PROVIDER__ || null,
    onChange: function (authState) {
      state.authState = authState;
      renderAuthArea();
      applyPermissionVisibility();
    },
  });
}

/* UI Performance & Telemetry (#115): measurement only, disabled by
 * default, transport injected by the deployment
 * (window.__TELEMETRY_TRANSPORT__); failure never affects the UI and
 * no query/prompt/response/secret content is ever captured. */
function createTelemetryController(config) {
  if (typeof window === "undefined" || !window.LlmTelemetry) {
    return null;
  }
  try {
    return window.LlmTelemetry.createTelemetry({
      config: {
        enabled: config.telemetryEnabled,
        environment: config.environment,
        sampleRate: config.telemetrySampleRate,
        batchSize: config.telemetryBatchSize,
        maxQueue: config.telemetryMaxQueue,
        thresholds: {
          slowRequestMs: config.telemetrySlowRequestMs,
          slowPageMs: config.telemetrySlowPageMs,
        },
      },
      transport: window.__TELEMETRY_TRANSPORT__ || null,
    });
  } catch (error) {
    return null;
  }
}

function createShellApiClient(config) {
  if (typeof window === "undefined" || !window.LlmApiClient) {
    return null;
  }
  return window.LlmApiClient.createApiClient({
    config: {
      apiBaseUrl: config.apiBaseUrl,
      timeoutMs: config.apiTimeoutMs,
      retry: { maxAttempts: config.apiRetryMaxAttempts },
    },
    /* The auth manager is the API client's provider: identity/scopes
       come from the backend, credentials (api-key mode) stay in its
       closure, and 401/403 land in distinct handlers. */
    authProvider: state.auth,
    hooks: {
      onRequestStart: function (event) {
        if (state.telemetry) {
          state.telemetry.apiHooks().onRequestStart(event);
        }
      },
      onRequestEnd: function (event) {
        if (state.telemetry) {
          state.telemetry.apiHooks().onRequestEnd(event);
        }
      },
      onLoadingChange: function (event) {
        setLoading(event.loading);
      },
      onError: function (error) {
        var descriptor = noteUiError(error);
        showAlert("error", descriptor
          ? descriptor.title + ": " + descriptor.message
          : "Algo deu errado. Tente novamente.");
        setGlobalStatus("error", "Erro ao comunicar com a API");
        if (state.auth) {
          var outcome = state.auth.handleApiError(error);
          if (outcome) {
            window.location.hash = "#/" + outcome.action;
          }
        }
      },
    },
  });
}

/* Permission-aware navigation: hide what the backend-declared scopes
   do not allow. UX only — the backend re-checks every request. */
function applyPermissionVisibility() {
  if (!state.auth) { return; }
  var visible = state.auth.visibleRoutes();
  document.querySelectorAll("[data-route]").forEach(function (link) {
    var route = link.getAttribute("data-route");
    var item = link.parentElement;
    var show = visible.indexOf(route) >= 0;
    if (item) { item.hidden = !show; }
    link.setAttribute("aria-hidden", String(!show));
    if (!show) { link.setAttribute("tabindex", "-1"); }
    else { link.removeAttribute("tabindex"); }
  });
}

function renderAuthArea() {
  var area = document.getElementById("auth-area");
  if (!area || !state.authState) { return; }
  area.textContent = "";
  var authState = state.authState;
  if (authState.authenticated) {
    var identity = document.createElement("span");
    identity.className = "auth-area__identity";
    identity.textContent = authState.identity &&
      (authState.identity.displayName || authState.identity.email ||
       authState.identity.id) || "Sessão autenticada";
    var logout = document.createElement("button");
    logout.className = "button button--ghost";
    logout.type = "button";
    logout.textContent = authState.status === "logging-out"
      ? "Saindo…" : "Sair";
    logout.disabled = authState.status === "logging-out";
    logout.addEventListener("click", function () {
      state.auth.logout().then(function () {
        window.location.hash = "#/login";
      });
    });
    area.appendChild(identity);
    area.appendChild(logout);
  } else {
    var login = document.createElement("a");
    login.className = "button button--ghost";
    login.href = "#/login";
    login.textContent = "Entrar";
    area.appendChild(login);
  }
}


/* ---------- Query Interface (#105) ------------------------------------- */
/* The page only collects the question; submission goes exclusively
   through the API Client (#103) ask() -> POST /ask, authorization is
   reflected from the auth layer (#104) and the backend re-checks.
   execution_id returned by the API is persisted in UI state and the
   user is taken to the Execution View. */

function createQueryController(config) {
  if (typeof window === "undefined" || !window.LlmQuery) {
    return null;
  }
  return window.LlmQuery.createQueryController({
    config: {
      queryMaxLength: config.queryMaxLength,
      queryRecentLimit: config.queryRecentLimit,
    },
    apiClient: state.apiClient,
    auth: state.auth,
    onChange: function (queryState) {
      state.queryState = queryState;
      if (queryState.executionId) {
        state.executionId = queryState.executionId;
      }
      if (state.route === "query") { renderQueryFeedback(); }
    },
  });
}

function el(tag, className, text) {
  var node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

function renderQueryFeedback() {
  var region = document.getElementById("query-feedback");
  if (!region || !state.queryState) { return; }
  var qs = state.queryState;
  region.textContent = "";
  var input = document.getElementById("query-input");
  var submit = document.getElementById("query-submit");
  var cancel = document.getElementById("query-cancel");
  var counter = document.getElementById("query-counter");
  if (counter) {
    counter.textContent = qs.query.length + " / " + qs.maxLength +
      " caracteres";
  }
  if (input) {
    input.disabled = qs.busy;
    input.setAttribute("aria-invalid",
      String(Boolean(qs.validationError)));
  }
  if (submit) {
    submit.disabled = !state.query || !state.query.canSubmit();
    submit.textContent = qs.busy ? "Analisando…" : "Analisar";
  }
  if (cancel) { cancel.hidden = !qs.busy; }

  if (qs.validationError) {
    var validation = el("p", "alert alert--warning",
      qs.validationError);
    validation.setAttribute("role", "alert");
    region.appendChild(validation);
  }
  if (qs.busy) {
    var processing = el("div", "query-feedback");
    processing.appendChild(el("p", null,
      qs.status === "loading"
        ? "Enviando consulta…" : "Analisando…"));
    processing.appendChild(renderPipeline(null));
    region.appendChild(processing);
  }
  if (qs.status === "success" && qs.executionId) {
    var success = el("div", "alert alert--success");
    success.setAttribute("role", "status");
    success.appendChild(el("p", null,
      "Execução criada: " + qs.executionId));
    var open = el("a", "button button--ghost",
      "Ver execução");
    open.href = "#/execution/" +
      encodeURIComponent(qs.executionId);
    success.appendChild(open);
    var cognitive = el("a", "button button--ghost",
      "Ver dashboard cognitivo");
    cognitive.href = "#/cognitive/" +
      encodeURIComponent(qs.executionId);
    success.appendChild(cognitive);
    region.appendChild(success);
    region.appendChild(renderPipeline(qs.executionStatus));
  }
  if ((qs.status === "error" || qs.status === "timeout" ||
       qs.status === "cancelled") && qs.error) {
    var errorBox = el("div", "alert alert--error");
    errorBox.setAttribute("role", "alert");
    errorBox.appendChild(el("p", null, qs.error.message));
    if (qs.error.correlationId) {
      errorBox.appendChild(el("p", "muted",
        "Código de correlação: " + qs.error.correlationId));
    }
    region.appendChild(errorBox);
  }
  renderRecentQueries();
}

function renderPipeline(executionStatus) {
  var list = el("ol", "query-pipeline");
  list.setAttribute("aria-label", "Estágios da execução");
  var stages = window.LlmQuery
    ? window.LlmQuery.pipelineState(executionStatus) : [];
  var marks = { done: "✓", active: "●", pending: "○" };
  var words = { done: "concluído", active: "em andamento",
                pending: "aguardando" };
  stages.forEach(function (stage) {
    var item = el("li", "query-pipeline__stage");
    item.setAttribute("data-state", stage.state);
    item.appendChild(el("span", null, marks[stage.state]));
    item.appendChild(el("span", null,
      stage.label + " (" + words[stage.state] + ")"));
    list.appendChild(item);
  });
  return list;
}

function renderRecentQueries() {
  var region = document.getElementById("query-recent");
  if (!region || !state.queryState) { return; }
  region.textContent = "";
  var recent = state.queryState.recent;
  if (!recent.length) { return; }
  region.appendChild(el("h2", null, "Consultas recentes"));
  var list = el("ul", "query-recent__list");
  recent.forEach(function (item) {
    var li = document.createElement("li");
    var chip = el("button", "query-chip", item.query);
    chip.type = "button";
    chip.addEventListener("click", function () {
      var input = document.getElementById("query-input");
      if (input) { input.value = item.query; input.focus(); }
      if (state.query) { state.query.setQuery(item.query); }
    });
    li.appendChild(chip);
    list.appendChild(li);
  });
  region.appendChild(list);
  var clear = el("button", "button button--ghost",
    "Limpar recentes");
  clear.type = "button";
  clear.addEventListener("click", function () {
    if (state.query) { state.query.clearRecent(); }
  });
  region.appendChild(clear);
}

function renderQueryPage(section) {
  var form = el("form", "query-form");
  form.setAttribute("novalidate", "");
  var label = el("label", null, "Faça sua pergunta");
  label.htmlFor = "query-input";
  var input = el("textarea", "query-input");
  input.id = "query-input";
  input.name = "query";
  input.rows = 4;
  input.maxLength = state.config.queryMaxLength;
  input.placeholder =
    "Ex.: Quais foram as vendas totais por mês?";
  input.setAttribute("aria-describedby",
    "query-help query-counter");
  if (state.queryState) { input.value = state.queryState.query; }
  var help = el("p", "muted",
    "A pergunta é enviada para análise; nenhum dado é inventado " +
    "pela interface. Enter envia; Shift+Enter quebra a linha.");
  help.id = "query-help";
  var meta = el("div", "query-meta");
  var counter = el("span", null, "0 / " +
    state.config.queryMaxLength + " caracteres");
  counter.id = "query-counter";
  counter.setAttribute("aria-live", "polite");
  meta.appendChild(counter);
  var actions = el("div", "query-actions");
  var cancel = el("button", "button button--ghost", "Cancelar");
  cancel.type = "button";
  cancel.id = "query-cancel";
  cancel.hidden = true;
  cancel.addEventListener("click", function () {
    if (state.query) { state.query.cancel(); }
  });
  var submit = el("button", "button", "Analisar");
  submit.type = "submit";
  submit.id = "query-submit";
  submit.disabled = true;
  actions.appendChild(cancel);
  actions.appendChild(submit);
  form.appendChild(label);
  form.appendChild(input);
  form.appendChild(help);
  form.appendChild(meta);
  form.appendChild(actions);

  input.addEventListener("input", function () {
    if (state.query) { state.query.setQuery(input.value); }
  });
  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!state.query) { return; }
    state.query.setQuery(input.value);
    state.query.submit().then(function (qs) {
      if (qs.status === "success" && qs.executionId) {
        window.location.hash = "#/execution/" +
          encodeURIComponent(qs.executionId);
      }
    });
  });
  section.appendChild(form);

  var feedback = el("div", "query-feedback");
  feedback.id = "query-feedback";
  feedback.setAttribute("aria-live", "polite");
  section.appendChild(feedback);

  if (window.LlmQuery && window.LlmQuery.QUERY_EXAMPLES.length) {
    var examples = el("div", "query-examples");
    examples.appendChild(el("h2", null, "Exemplos"));
    var list = el("ul", "query-examples__list");
    window.LlmQuery.QUERY_EXAMPLES.forEach(function (example) {
      var li = document.createElement("li");
      var chip = el("button", "query-chip", example);
      chip.type = "button";
      chip.addEventListener("click", function () {
        input.value = example;
        input.focus();
        if (state.query) { state.query.setQuery(example); }
      });
      li.appendChild(chip);
      list.appendChild(li);
    });
    examples.appendChild(list);
    section.appendChild(examples);
  }
  var recent = el("div", "query-recent");
  recent.id = "query-recent";
  section.appendChild(recent);
  renderQueryFeedback();
}

/* ---------- Execution Dashboard (#106) -------------------------------- */
/* Consumes GET execution + cognitive-state through the API Client
   (#103), reflects read authorization from #104 and receives the
   execution_id captured by the Query Interface (#105). Rendering
   uses textContent only; backend detail/secrets are never shown. */

function createExecutionDashboardController(config) {
  if (typeof window === "undefined" || !window.LlmExecution) {
    return null;
  }
  return window.LlmExecution.createExecutionController({
    config: {
      executionPollIntervalMs: config.executionPollIntervalMs,
      executionPollMaxAttempts: config.executionPollMaxAttempts,
    },
    apiClient: state.apiClient,
    auth: state.auth,
    onChange: function (dashboardState) {
      state.executionDashboardState = dashboardState;
      if (dashboardState.executionId) {
        state.executionId = dashboardState.executionId;
      }
      if (state.route === "execution") {
        renderExecutionDashboard();
      }
    },
  });
}

function executionPanel(title, wide) {
  var panel = el("section",
    "execution-panel" + (wide ? " execution-panel--wide" : ""));
  panel.appendChild(el("h3", null, title));
  return panel;
}

function appendMetadataRows(list, entries) {
  entries.forEach(function (entry) {
    var row = el("div", "execution-metadata__row");
    row.appendChild(el("dt", null, entry.key));
    row.appendChild(el("dd", null, entry.value));
    list.appendChild(row);
  });
}

function timestampRow(label, value) {
  var formatted = window.LlmExecution
    ? window.LlmExecution.formatTimestamp(value) : null;
  return {
    label: label,
    value: formatted || "não informado",
    dateTime: formatted ? value : null,
  };
}

function renderExecutionDashboard() {
  var region = document.getElementById("execution-dashboard");
  if (!region) { return; }
  var ds = state.executionDashboardState;
  region.textContent = "";
  if (!ds || ds.viewState === "idle") {
    var empty = el("p", "execution-empty",
      "Nenhuma execução selecionada. Envie uma consulta para começar.");
    region.appendChild(empty);
    var queryLink = el("a", "button", "Ir para Consulta");
    queryLink.href = "#/query";
    region.appendChild(queryLink);
    return;
  }

  var header = el("div", "execution-header");
  var headerText = el("div");
  headerText.appendChild(el("h2", null, "Dashboard da execução"));
  if (ds.executionId) {
    headerText.appendChild(el("p", "execution-id",
      "#" + ds.executionId));
  }
  header.appendChild(headerText);
  var actions = el("div", "execution-actions");
  var refresh = el("button", "button button--ghost",
    ds.busy ? "Atualizando…" : "Atualizar");
  refresh.type = "button";
  refresh.disabled = !ds.canRefresh;
  refresh.setAttribute("aria-label",
    "Atualizar estado da execução manualmente");
  refresh.addEventListener("click", function () {
    if (state.executionDashboard) {
      state.executionDashboard.refresh();
    }
  });
  actions.appendChild(refresh);
  if (ds.canCancel) {
    var cancel = el("button", "button button--ghost",
      ds.cancelling ? "Cancelando…" : "Cancelar execução");
    cancel.type = "button";
    cancel.disabled = ds.cancelling;
    cancel.addEventListener("click", function () {
      if (state.executionDashboard) {
        state.executionDashboard.cancel();
      }
    });
    actions.appendChild(cancel);
  }
  header.appendChild(actions);
  region.appendChild(header);

  if (ds.viewState === "loading") {
    var loading = el("div", "execution-skeleton",
      "Carregando execução…");
    loading.setAttribute("role", "status");
    loading.setAttribute("aria-live", "polite");
    loading.setAttribute("aria-busy", "true");
    region.appendChild(loading);
    return;
  }

  if (ds.error && !ds.execution) {
    var errorBox = el("div", "alert alert--error");
    errorBox.setAttribute("role", "alert");
    errorBox.appendChild(el("p", null, ds.error.message));
    if (ds.error.correlationId) {
      errorBox.appendChild(el("p", "execution-muted",
        "Código de correlação: " + ds.error.correlationId));
    }
    region.appendChild(errorBox);
    return;
  }

  if (ds.viewState === "partial") {
    var partial = el("div", "alert alert--warning");
    partial.setAttribute("role", "status");
    partial.appendChild(el("p", null,
      "Dados parciais: o estado principal da execução foi " +
      "carregado, mas parte das informações está indisponível."));
    if (ds.cognitiveError) {
      partial.appendChild(el("p", null, ds.cognitiveError.message));
    }
    if (ds.error) {
      partial.appendChild(el("p", null, ds.error.message));
    }
    if (ds.consistencyWarning) {
      partial.appendChild(el("p", null, ds.consistencyWarning));
    }
    region.appendChild(partial);
  }

  var execution = ds.execution;
  if (!execution) { return; }
  var grid = el("div", "execution-grid");

  var summary = executionPanel("Resumo");
  var status = el("p", "execution-status");
  status.setAttribute("data-tone", ds.status.tone);
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  status.appendChild(el("span", null, ds.status.mark));
  status.appendChild(el("span", null, ds.status.label));
  summary.appendChild(status);
  var summaryList = el("dl", "execution-metadata");
  var duration = window.LlmExecution.formatDuration(
    execution.durationMs);
  appendMetadataRows(summaryList, [
    { key: "execution_id", value: execution.executionId },
    { key: "Status declarado", value: execution.status },
    { key: "Duração", value: duration || "não informada" },
    { key: "Última atualização da tela",
      value: window.LlmExecution.formatTimestamp(ds.lastUpdatedAt) ||
        "não informada" },
  ]);
  summary.appendChild(summaryList);
  if (ds.polling.active) {
    summary.appendChild(el("p", "execution-muted",
      "Atualização automática ativa enquanto a execução não termina."));
  } else if (ds.polling.exhausted) {
    summary.appendChild(el("p", "execution-muted",
      "Limite de atualizações automáticas atingido. " +
      "Use Atualizar para consultar novamente."));
  }
  grid.appendChild(summary);

  var lifecycle = executionPanel("Ciclo de vida");
  var lifecycleList = el("ol", "execution-lifecycle");
  lifecycleList.setAttribute("aria-label", "Ciclo de vida da execução");
  var lifecycleWords = {
    done: "concluído", active: "em andamento", pending: "aguardando",
    failed: "encerrado com falha", unknown: "estado desconhecido",
  };
  var lifecycleMarks = {
    done: "✓", active: "●", pending: "○", failed: "✕", unknown: "?",
  };
  ds.lifecycle.forEach(function (step) {
    var item = el("li", "execution-lifecycle__step");
    item.setAttribute("data-state", step.state);
    item.appendChild(el("span", null, lifecycleMarks[step.state]));
    item.appendChild(el("span", null,
      step.label + " (" + lifecycleWords[step.state] + ")"));
    lifecycleList.appendChild(item);
  });
  lifecycle.appendChild(lifecycleList);
  grid.appendChild(lifecycle);

  var pipeline = executionPanel("Pipeline cognitivo", true);
  if (ds.progress) {
    var progressBox = el("div", "execution-progress");
    var progressLabel = el("p", null, ds.progress.label);
    progressLabel.id = "execution-progress-label";
    var progress = document.createElement("progress");
    progress.max = ds.progress.total;
    progress.value = ds.progress.completed;
    progress.setAttribute("aria-labelledby",
      "execution-progress-label");
    progress.setAttribute("aria-valuetext", ds.progress.label);
    progressBox.appendChild(progressLabel);
    progressBox.appendChild(progress);
    pipeline.appendChild(progressBox);
  } else {
    pipeline.appendChild(el("p", "execution-muted",
      "Progresso cognitivo não informado pela API."));
  }
  if (ds.stages.length) {
    var stageList = el("ol", "execution-stages");
    stageList.setAttribute("aria-label", "Estágios cognitivos");
    ds.stages.forEach(function (stage) {
      var item = el("li", "execution-stage");
      item.setAttribute("data-state", stage.state);
      item.appendChild(el("span", null, stage.mark));
      item.appendChild(el("span", null,
        stage.label + " (" + stage.stateLabel + ")"));
      var stageDuration = window.LlmExecution.formatDuration(
        stage.durationMs);
      if (stageDuration) {
        item.appendChild(el("span", "execution-stage__meta",
          stageDuration));
      }
      stageList.appendChild(item);
    });
    pipeline.appendChild(stageList);
  }
  grid.appendChild(pipeline);

  var answer = executionPanel("Resposta", true);
  if (ds.answer) {
    answer.appendChild(el("div", "execution-answer", ds.answer));
  } else if (execution.status === "completed") {
    answer.appendChild(el("p", "execution-empty",
      "A execução foi concluída, mas a API não retornou uma " +
      "resposta textual."));
  } else if (execution.status === "failed" ||
             execution.status === "cancelled" ||
             execution.status === "timeout") {
    answer.appendChild(el("p", "execution-empty",
      "Nenhuma resposta final foi retornada para esta execução."));
    if (execution.error && execution.error.code) {
      answer.appendChild(el("p", "execution-muted",
        "Código do erro: " + execution.error.code));
    }
  } else {
    answer.appendChild(el("p", "execution-empty",
      "A resposta aparecerá aqui quando a API a retornar."));
  }
  grid.appendChild(answer);

  var metadata = executionPanel("Metadados e horários", true);
  var metadataList = el("dl", "execution-metadata");
  [
    timestampRow("Criada em", execution.createdAt),
    timestampRow("Iniciada em", execution.startedAt),
    timestampRow("Finalizada em", execution.finishedAt),
  ].forEach(function (row) {
    var wrapper = el("div", "execution-metadata__row");
    wrapper.appendChild(el("dt", null, row.label));
    var dd = document.createElement("dd");
    if (row.dateTime) {
      var time = document.createElement("time");
      time.dateTime = row.dateTime;
      time.textContent = row.value;
      dd.appendChild(time);
    } else {
      dd.textContent = row.value;
    }
    wrapper.appendChild(dd);
    metadataList.appendChild(wrapper);
  });
  appendMetadataRows(metadataList, [
    { key: "correlation_id",
      value: execution.correlationId || "não informado" },
  ]);
  appendMetadataRows(metadataList, ds.metadataEntries);
  appendMetadataRows(metadataList, ds.resultMetadataEntries.map(
    function (entry) {
      return { key: "result." + entry.key, value: entry.value };
    }));
  metadata.appendChild(metadataList);
  grid.appendChild(metadata);

  var navigation = executionPanel("Detalhes da execução", true);
  var navList = el("ul", "execution-navigation");
  ds.navigation.forEach(function (link) {
    var item = document.createElement("li");
    var anchor = el("a", null, link.label);
    anchor.href = link.href;
    anchor.setAttribute("aria-label",
      link.label + " da execução " + execution.executionId);
    item.appendChild(anchor);
    navList.appendChild(item);
  });
  navigation.appendChild(navList);
  grid.appendChild(navigation);

  region.appendChild(grid);
}

function renderExecutionPage(section, route) {
  var dashboard = el("div", "execution-dashboard");
  dashboard.id = "execution-dashboard";
  dashboard.setAttribute("aria-live", "off");
  section.appendChild(dashboard);
  var executionId = route.param || state.executionId;
  if (!state.executionDashboard) {
    dashboard.appendChild(el("p", "execution-empty",
      "Dashboard de execução indisponível nesta implantação."));
    return;
  }
  if (!executionId) {
    state.executionDashboard.load(null);
    renderExecutionDashboard();
    return;
  }
  state.executionId = executionId;
  var current = state.executionDashboard.getState();
  if (current.executionId !== executionId ||
      current.viewState === "idle") {
    state.executionDashboard.load(executionId);
    renderExecutionDashboard();
  } else {
    renderExecutionDashboard();
    /* Returning to a non-terminal execution resumes bounded polling
       through a fresh backend read; terminal data is not refetched
       automatically. */
    if (current.status && current.status.nonTerminal &&
        !current.busy) {
      state.executionDashboard.refresh();
      renderExecutionDashboard();
    }
  }
}

function renderExecutionDetailPlaceholder(section, route) {
  var executionId = route.param || state.executionId;
  if (executionId) {
    state.executionId = executionId;
    section.appendChild(el("p", "execution-id",
      "Execução: #" + executionId));
    var back = el("a", "button button--ghost",
      "Voltar ao dashboard da execução");
    back.href = "#/execution/" + encodeURIComponent(executionId);
    section.appendChild(back);
  } else {
    section.appendChild(el("p", "execution-empty",
      "Nenhuma execução selecionada."));
  }
}


/* ---------- Cognitive Trace Visualization (#107) ---------------------- */
/* Consumes GET /executions/{id}/trace through the API Client (#103)
   getExecutionTrace(), reflects read authorization from #104 and is
   reached from the Execution Dashboard (#106). Events render in
   backend order with textContent only; metadata arrives sanitized
   from the trace layer and secrets are never shown. */

function createTraceController(config) {
  if (typeof window === "undefined" || !window.LlmTrace) {
    return null;
  }
  return window.LlmTrace.createTraceController({
    config: {
      tracePollIntervalMs: config.tracePollIntervalMs,
      tracePollMaxAttempts: config.tracePollMaxAttempts,
      traceMaxEvents: config.traceMaxEvents,
    },
    apiClient: state.apiClient,
    auth: state.auth,
    onChange: function (traceState) {
      state.traceViewState = traceState;
      if (traceState.executionId) {
        state.executionId = traceState.executionId;
      }
      if (state.route === "trace") { renderTraceView(); }
    },
  });
}

function tracePanel(title) {
  var panel = el("section", "trace-panel");
  panel.appendChild(el("h3", null, title));
  return panel;
}

function appendTraceRows(list, entries) {
  entries.forEach(function (entry) {
    var row = el("div", "trace-metadata__row");
    row.appendChild(el("dt", null, entry.key));
    row.appendChild(el("dd", null, entry.value));
    list.appendChild(row);
  });
}

function traceTimeText(value) {
  var formatted = window.LlmTrace
    ? window.LlmTrace.formatTimestamp(value) : null;
  return formatted || "horário não informado";
}

function renderTraceEvent(event, ts) {
  var item = el("li", "trace-event");
  item.setAttribute("data-state", event.state);
  var expanded = Boolean(ts.expandedKeys[event.key]);
  var button = el("button", "trace-event__button");
  button.type = "button";
  button.setAttribute("aria-expanded", String(expanded));
  button.setAttribute("aria-current",
    String(ts.selectedKey === event.key));
  button.setAttribute("aria-label",
    "Evento " + event.sequence + ": " +
    (event.eventType || "tipo não informado") +
    " (" + event.stateLabel + ")");
  button.appendChild(el("span", "trace-event__mark", event.mark));
  button.appendChild(el("span", null,
    "#" + event.sequence + " " +
    (event.eventType || "evento sem tipo declarado") +
    " (" + event.stateLabel + ")"));
  button.appendChild(el("span", "trace-event__meta",
    traceTimeText(event.timestamp)));
  var duration = window.LlmTrace.formatDuration(event.durationMs);
  if (duration) {
    button.appendChild(el("span", "trace-event__meta", duration));
  }
  button.addEventListener("click", function () {
    if (!state.traceView) { return; }
    if (ts.selectedKey === event.key) {
      state.traceView.toggleEvent(event.key);
    } else {
      state.traceView.select(event.key);
    }
  });
  item.appendChild(button);
  if (expanded) {
    var details = el("div", "trace-event__details");
    var list = el("dl", "trace-metadata");
    appendTraceRows(list, [
      { key: "event_id", value: event.eventId || "não informado" },
      { key: "componente",
        value: event.component || "não informado" },
      { key: "categoria", value: event.category },
    ]);
    appendTraceRows(list, event.metadataEntries);
    details.appendChild(list);
    item.appendChild(details);
  }
  return item;
}

function renderTraceDetails(ts) {
  var panel = tracePanel("Detalhes do evento");
  var event = ts.selectedEvent;
  if (!event) {
    panel.appendChild(el("p", "trace-empty",
      "Selecione um evento da timeline para ver os detalhes " +
      "declarados pelo backend."));
    return panel;
  }
  var list = el("dl", "trace-metadata");
  var stageLabel = "não informado";
  ts.groups.forEach(function (group) {
    if (group.id === event.stageId) { stageLabel = group.label; }
  });
  appendTraceRows(list, [
    { key: "Estágio", value: stageLabel },
    { key: "Status", value: event.stateLabel },
    { key: "Tipo", value: event.eventType || "não informado" },
    { key: "Horário", value: traceTimeText(event.timestamp) },
    { key: "Duração",
      value: window.LlmTrace.formatDuration(event.durationMs) ||
        "não informada" },
    { key: "event_id", value: event.eventId || "não informado" },
    { key: "execution_id", value: event.executionId },
    { key: "correlation_id",
      value: event.correlationId || ts.correlationId ||
        "não informado" },
  ]);
  panel.appendChild(list);
  panel.appendChild(el("h4", null, "Metadata (sanitizada)"));
  if (event.metadataEntries.length) {
    var metadata = el("dl", "trace-metadata");
    appendTraceRows(metadata, event.metadataEntries);
    panel.appendChild(metadata);
  } else {
    panel.appendChild(el("p", "trace-empty",
      "Nenhuma metadata segura declarada para este evento."));
  }
  return panel;
}

function renderTraceView() {
  var region = document.getElementById("trace-view");
  if (!region) { return; }
  var ts = state.traceViewState;
  region.textContent = "";
  if (!ts || ts.viewState === "idle") {
    region.appendChild(el("p", "trace-empty",
      "Nenhuma execução selecionada. Abra o trace a partir do " +
      "dashboard de uma execução."));
    var queryLink = el("a", "button", "Ir para Consulta");
    queryLink.href = "#/query";
    region.appendChild(queryLink);
    return;
  }

  var header = el("div", "trace-header");
  var headerText = el("div");
  headerText.appendChild(el("h2", null, "Trace cognitivo"));
  if (ts.executionId) {
    headerText.appendChild(el("p", "trace-id",
      "#" + ts.executionId));
  }
  header.appendChild(headerText);
  var actions = el("div", "trace-actions");
  var back = el("a", "button button--ghost",
    "Voltar ao dashboard");
  back.href = "#/execution/" +
    encodeURIComponent(ts.executionId || "");
  actions.appendChild(back);
  var refresh = el("button", "button button--ghost",
    ts.busy ? "Atualizando…" : "Atualizar");
  refresh.type = "button";
  refresh.disabled = !ts.canRefresh;
  refresh.setAttribute("aria-label",
    "Atualizar trace manualmente");
  refresh.addEventListener("click", function () {
    if (state.traceView) { state.traceView.refresh(); }
  });
  actions.appendChild(refresh);
  var expand = el("button", "button button--ghost", "Expandir tudo");
  expand.type = "button";
  expand.addEventListener("click", function () {
    if (state.traceView) { state.traceView.expandAll(); }
  });
  actions.appendChild(expand);
  var collapse = el("button", "button button--ghost",
    "Recolher tudo");
  collapse.type = "button";
  collapse.addEventListener("click", function () {
    if (state.traceView) { state.traceView.collapseAll(); }
  });
  actions.appendChild(collapse);
  header.appendChild(actions);
  region.appendChild(header);

  if (ts.viewState === "loading") {
    var loading = el("div", "trace-skeleton", "Carregando trace…");
    loading.setAttribute("role", "status");
    loading.setAttribute("aria-live", "polite");
    loading.setAttribute("aria-busy", "true");
    region.appendChild(loading);
    return;
  }

  if (ts.error && !ts.trace) {
    var errorBox = el("div", "alert alert--error");
    errorBox.setAttribute("role", "alert");
    errorBox.appendChild(el("p", null, ts.error.message));
    if (ts.error.correlationId) {
      errorBox.appendChild(el("p", "trace-muted",
        "Código de correlação: " + ts.error.correlationId));
    }
    region.appendChild(errorBox);
    return;
  }

  if (ts.viewState === "empty") {
    region.appendChild(el("p", "trace-empty",
      "O backend não retornou eventos de trace para esta " +
      "execução."));
    return;
  }

  if (ts.viewState === "partial" || ts.viewState === "unknown") {
    var partial = el("div", "alert alert--warning");
    partial.setAttribute("role", "status");
    var text = ts.viewState === "unknown"
      ? "O status declarado da execução é desconhecido; os " +
        "eventos são exibidos como retornados."
      : "Trace parcial: parte das informações está indisponível " +
        "ou há erros registrados.";
    partial.appendChild(el("p", null, text));
    if (ts.truncated) {
      partial.appendChild(el("p", null,
        "Exibindo " + ts.events.length + " de " + ts.totalEvents +
        " eventos (limite da interface)."));
    }
    if (ts.error) {
      partial.appendChild(el("p", null, ts.error.message));
    }
    region.appendChild(partial);
  }

  var summary = el("p", "trace-muted",
    "Status declarado: " + (ts.status || "não informado") +
    " · " + ts.totalEvents + " evento(s)" +
    (ts.correlationId
      ? " · correlation_id: " + ts.correlationId : "") +
    (ts.polling.active
      ? " · atualização automática ativa" : "") +
    (ts.polling.exhausted
      ? " · limite de atualizações automáticas atingido" : ""));
  summary.setAttribute("role", "status");
  summary.setAttribute("aria-live", "polite");
  region.appendChild(summary);
  if (ts.activeEvent) {
    region.appendChild(el("p", "trace-muted",
      "Evento ativo: #" + ts.activeEvent.sequence + " " +
      (ts.activeEvent.eventType || "tipo não informado")));
  }

  var layout = el("div", "trace-layout");
  var timeline = tracePanel("Timeline");
  var groups = el("ol", "trace-groups");
  groups.setAttribute("aria-label",
    "Estágios e eventos do trace na ordem do backend");
  ts.groups.forEach(function (group) {
    var groupItem = el("li", "trace-group");
    groupItem.setAttribute("data-tone", group.tone);
    groupItem.setAttribute("data-state", group.state);
    var collapsed = Boolean(ts.collapsedGroups[group.id]);
    var toggle = el("button", "trace-group__toggle");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.appendChild(el("span", null, group.mark));
    toggle.appendChild(el("span", null,
      group.label + " (" + group.stateLabel + ")"));
    toggle.appendChild(el("span", "trace-group__meta",
      group.events.length + " evento(s)"));
    toggle.addEventListener("click", function () {
      if (state.traceView) { state.traceView.toggleGroup(group.id); }
    });
    groupItem.appendChild(toggle);
    if (!collapsed) {
      if (group.events.length) {
        var eventList = el("ol", "trace-events");
        group.events.forEach(function (event) {
          eventList.appendChild(renderTraceEvent(event, ts));
        });
        groupItem.appendChild(eventList);
      } else {
        groupItem.appendChild(el("p", "trace-empty",
          "Nenhum evento declarado neste estágio."));
      }
    }
    groups.appendChild(groupItem);
  });
  timeline.appendChild(groups);
  layout.appendChild(timeline);
  layout.appendChild(renderTraceDetails(ts));
  region.appendChild(layout);

  if (ts.errors.length) {
    var errorsPanel = tracePanel("Erros registrados");
    var errorList = el("ul", "trace-errors");
    ts.errors.forEach(function (error) {
      var item = el("li", null,
        (error.errorType || "erro") + " — " + error.message +
        " (" + traceTimeText(error.timestamp) + ")" +
        (error.recoverable ? " · recuperável" : ""));
      errorList.appendChild(item);
    });
    errorsPanel.appendChild(errorList);
    region.appendChild(errorsPanel);
  }
  if (ts.metrics.length) {
    var metricsPanel = tracePanel("Métricas declaradas");
    var metricList = el("ul", "trace-metrics");
    ts.metrics.forEach(function (metric) {
      metricList.appendChild(el("li", null,
        metric.name + ": " +
        (metric.value === null ? "não informado" : metric.value) +
        (metric.unit ? " " + metric.unit : "")));
    });
    metricsPanel.appendChild(metricList);
    region.appendChild(metricsPanel);
  }
}

function renderTracePage(section, route) {
  var view = el("div", "trace-view");
  view.id = "trace-view";
  view.setAttribute("aria-live", "off");
  section.appendChild(view);
  var executionId = route.param || state.executionId;
  if (!state.traceView) {
    view.appendChild(el("p", "trace-empty",
      "Visualização de trace indisponível nesta implantação."));
    return;
  }
  if (!executionId) {
    state.traceView.load(null);
    renderTraceView();
    return;
  }
  state.executionId = executionId;
  var current = state.traceView.getState();
  if (current.executionId !== executionId ||
      current.viewState === "idle") {
    state.traceView.load(executionId);
    renderTraceView();
  } else {
    renderTraceView();
    if (current.nonTerminal && !current.busy) {
      state.traceView.refresh();
      renderTraceView();
    }
  }
}


/* ---------- Memory & Knowledge Views (#108) -------------------------- */
function createRetrievalController(kind, config) {
  if (typeof window === "undefined" || !window.LlmMemoryKnowledge) {
    return null;
  }
  var factory = kind === "memory"
    ? window.LlmMemoryKnowledge.createMemoryController
    : window.LlmMemoryKnowledge.createKnowledgeController;
  return factory({
    config: config, apiClient: state.apiClient, auth: state.auth,
    onChange: function (viewState) {
      if (kind === "memory") { state.memoryViewState = viewState; }
      else { state.knowledgeViewState = viewState; }
      if (viewState.executionId) {
        state.executionId = viewState.executionId;
      }
      if (state.route === kind) { renderRetrievalView(kind); }
    },
  });
}
function retrievalRows(list, entries) {
  entries.forEach(function (entry) {
    var row = el("div", "retrieval-metadata__row");
    row.appendChild(el("dt", null, entry.key));
    row.appendChild(el("dd", null, entry.value));
    list.appendChild(row);
  });
}
function renderRetrievalDetails(kind, viewState) {
  var panel = el("section", "retrieval-panel");
  panel.appendChild(el("h3", null, "Detalhes"));
  var item = viewState.selectedItem;
  if (!item) {
    panel.appendChild(el("p", "retrieval-muted",
      "Selecione um item para ver os detalhes declarados."));
    return panel;
  }
  var list = el("dl", "retrieval-metadata");
  var rows = [
    { key: "Tipo", value: kind === "memory" ? "memória" : "conhecimento" },
    { key: "Origem", value: item.sourceLabel },
  ];
  if (item.id) { rows.push({ key: "Identificador", value: item.id }); }
  if (item.relevance !== null) {
    rows.push({ key: "Relevância", value: String(item.relevance) });
  }
  var time = window.LlmMemoryKnowledge.formatTimestamp(item.timestamp);
  if (time) { rows.push({ key: "Recuperação", value: time }); }
  retrievalRows(list, rows);
  retrievalRows(list, item.sourceEntries);
  retrievalRows(list, item.metadataEntries);
  panel.appendChild(list);
  if (item.content) {
    panel.appendChild(el("h4", null, "Conteúdo sanitizado"));
    panel.appendChild(el("p", "retrieval-content", item.content));
    if (item.contentTruncated) {
      panel.appendChild(el("p", "retrieval-muted",
        "Conteúdo truncado para exibição segura."));
    }
  }
  return panel;
}
function renderRetrievalView(kind) {
  var region = document.getElementById(kind + "-view");
  if (!region) { return; }
  region.textContent = "";
  var viewState = kind === "memory"
    ? state.memoryViewState : state.knowledgeViewState;
  var controller = kind === "memory"
    ? state.memoryView : state.knowledgeView;
  var other = kind === "memory" ? "knowledge" : "memory";
  var nav = el("nav", "retrieval-nav");
  nav.setAttribute("aria-label", "Navegação da execução");
  [["execution", "Dashboard"], ["trace", "Trace"],
   [other, other === "memory" ? "Memória" : "Conhecimento"]]
    .forEach(function (pair) {
      var link = el("a", "button button--ghost", pair[1]);
      link.href = "#/" + pair[0] + "/" +
        encodeURIComponent(state.executionId || "");
      nav.appendChild(link);
    });
  region.appendChild(nav);
  if (!viewState || !viewState.executionId) {
    region.appendChild(el("p", "retrieval-muted",
      "Nenhuma execução selecionada. Abra esta área a partir do " +
      "dashboard da execução."));
    return;
  }
  var header = el("div", "retrieval-header");
  header.appendChild(el("p", "retrieval-muted",
    "Execução #" + viewState.executionId));
  var actions = el("div", "retrieval-actions");
  var refresh = el("button", "button button--ghost", "Atualizar");
  refresh.type = "button"; refresh.disabled = viewState.busy;
  refresh.addEventListener("click", function () {
    if (controller) { controller.refresh(); }
  });
  actions.appendChild(refresh);
  if (viewState.canSortByRelevance) {
    var sort = el("button", "button button--ghost",
      viewState.sort === "relevance"
        ? "Ordem do backend" : "Ordenar por relevância");
    sort.type = "button";
    sort.addEventListener("click", function () {
      if (controller) {
        controller.setSort(viewState.sort === "relevance"
          ? "backend" : "relevance");
      }
    });
    actions.appendChild(sort);
  }
  header.appendChild(actions); region.appendChild(header);
  if (viewState.viewState === "loading") {
    var loading = el("div", "retrieval-skeleton",
      "Carregando dados recuperados…");
    loading.setAttribute("role", "status");
    region.appendChild(loading); return;
  }
  if (viewState.error && !viewState.model) {
    var box = el("div", "alert alert--error");
    box.setAttribute("role", "alert");
    box.appendChild(el("p", null, viewState.error.message));
    region.appendChild(box); return;
  }
  if (viewState.viewState === "empty") {
    region.appendChild(el("p", "retrieval-muted",
      kind === "memory"
        ? "Nenhuma memória foi recuperada para esta execução."
        : "Nenhuma fonte de conhecimento foi recuperada para " +
          "esta execução."));
    return;
  }
  var summary = viewState.summary;
  if (summary) {
    var text = summary.total + " item(ns) declarado(s); " +
      summary.shown + " exibido(s) em " + summary.groups +
      " origem(ns).";
    if (summary.relevanceCount) {
      text += " Relevância declarada entre " +
        summary.relevanceMin + " e " + summary.relevanceMax + ".";
    }
    if (summary.truncated) {
      text += " Lista truncada pelo limite de exibição.";
    }
    region.appendChild(el("p", "retrieval-muted", text));
  }
  var layout = el("div", "retrieval-layout");
  var listPanel = el("section", "retrieval-panel");
  listPanel.appendChild(el("h3", null,
    kind === "memory" ? "Memórias recuperadas" : "Fontes recuperadas"));
  var groups = el("ol", "retrieval-groups");
  groups.setAttribute("aria-label", "Itens agrupados por origem");
  viewState.groups.forEach(function (group) {
    var groupItem = el("li", null);
    var collapsed = Boolean(viewState.collapsedGroups[group.id]);
    var toggle = el("button", "retrieval-group__toggle",
      (collapsed ? "▸ " : "▾ ") + group.label +
      " (" + group.items.length + ")");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.addEventListener("click", function () {
      if (controller) { controller.toggleGroup(group.id); }
    });
    groupItem.appendChild(toggle);
    if (!collapsed) {
      var items = el("ol", "retrieval-items");
      group.items.forEach(function (item) {
        var li = el("li", "retrieval-item");
        var expanded = Boolean(viewState.expandedKeys[item.key]);
        var button = el("button", "retrieval-item__button",
          (expanded ? "▾ " : "▸ ") + item.title +
          (item.relevance !== null
            ? " — relevância " + item.relevance : ""));
        button.type = "button";
        button.setAttribute("aria-expanded", String(expanded));
        if (viewState.selectedKey === item.key) {
          button.setAttribute("aria-current", "true");
        }
        button.addEventListener("click", function () {
          if (controller) { controller.toggleItem(item.key); }
        });
        li.appendChild(button);
        if (item.preview) {
          li.appendChild(el("p", "retrieval-content",
            expanded && item.content ? item.content : item.preview));
        }
        var time = window.LlmMemoryKnowledge
          .formatTimestamp(item.timestamp);
        if (time) {
          li.appendChild(el("p", "retrieval-meta", time));
        }
        items.appendChild(li);
      });
      groupItem.appendChild(items);
    }
    groups.appendChild(groupItem);
  });
  listPanel.appendChild(groups);
  if (viewState.pageCount > 1) {
    var pager = el("div", "retrieval-pagination");
    var prev = el("button", "button button--ghost", "Anterior");
    prev.type = "button"; prev.disabled = viewState.page <= 1;
    prev.addEventListener("click", function () {
      if (controller) { controller.previousPage(); }
    });
    var next = el("button", "button button--ghost", "Próxima");
    next.type = "button";
    next.disabled = viewState.page >= viewState.pageCount;
    next.addEventListener("click", function () {
      if (controller) { controller.nextPage(); }
    });
    pager.appendChild(prev);
    pager.appendChild(el("span", null, "Página " + viewState.page +
      " de " + viewState.pageCount));
    pager.appendChild(next); listPanel.appendChild(pager);
  }
  layout.appendChild(listPanel);
  layout.appendChild(renderRetrievalDetails(kind, viewState));
  region.appendChild(layout);
}
function renderRetrievalPage(section, route, kind) {
  var view = el("div", "retrieval-view");
  view.id = kind + "-view"; view.setAttribute("aria-live", "off");
  section.appendChild(view);
  var controller = kind === "memory"
    ? state.memoryView : state.knowledgeView;
  var executionId = route.param || state.executionId;
  if (!controller) {
    view.appendChild(el("p", "retrieval-muted",
      "Visualização indisponível nesta implantação."));
    return;
  }
  if (!executionId) {
    controller.load(null); renderRetrievalView(kind); return;
  }
  state.executionId = executionId;
  var current = controller.getState();
  if (current.executionId !== executionId ||
      current.viewState === "idle") {
    controller.load(executionId);
  }
  renderRetrievalView(kind);
}


/* ---------- Learning & Evolution Views (#109) ------------------------ */
/* Consumes getLearning()/getEvolution() through the API Client (#103),
   reflects read authorization from #104 and cross-links dashboard
   (#106), trace (#107) and memory/knowledge (#108). The UI never
   implements learning/evolution or executes adaptations; risk,
   status, before/after and history render only when declared. */
function createCognitiveController(kind, config) {
  if (typeof window === "undefined" || !window.LlmLearningEvolution) {
    return null;
  }
  var factory = kind === "learning"
    ? window.LlmLearningEvolution.createLearningController
    : window.LlmLearningEvolution.createEvolutionController;
  return factory({
    config: config, apiClient: state.apiClient, auth: state.auth,
    onChange: function (viewState) {
      if (kind === "learning") { state.learningViewState = viewState; }
      else { state.evolutionViewState = viewState; }
      if (viewState.executionId) {
        state.executionId = viewState.executionId;
      }
      if (state.route === kind) { renderCognitiveView(kind); }
    },
  });
}
function cognitiveRows(list, entries) {
  entries.forEach(function (entry) {
    var row = el("div", "cognitive-metadata__row");
    row.appendChild(el("dt", null, entry.key));
    row.appendChild(el("dd", null, entry.value));
    list.appendChild(row);
  });
}
function renderCognitiveDetails(kind, viewState) {
  var panel = el("section", "cognitive-panel");
  panel.appendChild(el("h3", null, "Detalhes"));
  var event = viewState.selectedEvent;
  if (!event) {
    panel.appendChild(el("p", "cognitive-muted",
      "Selecione um evento para ver os detalhes declarados."));
    return panel;
  }
  var list = el("dl", "cognitive-metadata");
  var rows = [{ key: "Categoria", value: event.categoryLabel }];
  if (event.id) { rows.push({ key: "Identificador", value: event.id }); }
  if (event.type) { rows.push({ key: "Tipo", value: event.type }); }
  if (event.confidence !== null) {
    rows.push({ key: "Confiança declarada",
      value: String(event.confidence) });
  }
  if (event.success !== null) {
    rows.push({ key: "Sucesso declarado",
      value: event.success ? "sim" : "não" });
  }
  if (event.applied !== null) {
    rows.push({ key: "Adaptação aplicada (declarado)",
      value: event.applied ? "sim" : "não" });
  }
  if (event.trigger) {
    rows.push({ key: "Gatilho declarado", value: event.trigger });
  }
  if (event.riskLevel) {
    rows.push({ key: "Nível de risco declarado",
      value: event.riskLevel });
  }
  if (event.status) {
    rows.push({ key: "Status declarado", value: event.status });
  }
  if (event.evaluationRef) {
    rows.push({ key: "Avaliação relacionada (declarada)",
      value: event.evaluationRef });
  }
  var time = window.LlmLearningEvolution
    .formatTimestamp(event.timestamp);
  if (time) { rows.push({ key: "Horário", value: time }); }
  cognitiveRows(list, rows);
  cognitiveRows(list, event.provenanceEntries);
  cognitiveRows(list, event.resultEntries);
  cognitiveRows(list, event.metadataEntries);
  panel.appendChild(list);
  if (event.beforeAfter) {
    panel.appendChild(el("h4", null, "Antes / depois (declarado)"));
    if (event.beforeAfter.before) {
      panel.appendChild(el("p", "cognitive-content",
        "Antes: " + event.beforeAfter.before));
    }
    if (event.beforeAfter.after) {
      panel.appendChild(el("p", "cognitive-content",
        "Depois: " + event.beforeAfter.after));
    }
  }
  if (event.description) {
    panel.appendChild(el("h4", null, "Descrição sanitizada"));
    panel.appendChild(el("p", "cognitive-content", event.description));
    if (event.descriptionTruncated) {
      panel.appendChild(el("p", "cognitive-muted",
        "Descrição truncada para exibição segura."));
    }
  }
  return panel;
}
function renderCognitiveView(kind) {
  var region = document.getElementById(kind + "-view");
  if (!region) { return; }
  region.textContent = "";
  var viewState = kind === "learning"
    ? state.learningViewState : state.evolutionViewState;
  var controller = kind === "learning"
    ? state.learningView : state.evolutionView;
  var other = kind === "learning" ? "evolution" : "learning";
  var nav = el("nav", "cognitive-nav");
  nav.setAttribute("aria-label", "Navegação da execução");
  [["execution", "Dashboard"], ["trace", "Trace"],
   ["memory", "Memória"], ["knowledge", "Conhecimento"],
   [other, other === "learning" ? "Aprendizado" : "Evolução"]]
    .forEach(function (pair) {
      var link = el("a", "button button--ghost", pair[1]);
      link.href = "#/" + pair[0] + "/" +
        encodeURIComponent(state.executionId || "");
      nav.appendChild(link);
    });
  region.appendChild(nav);
  if (!viewState || !viewState.executionId) {
    region.appendChild(el("p", "cognitive-muted",
      "Nenhuma execução selecionada. Abra esta área a partir do " +
      "dashboard da execução."));
    return;
  }
  var header = el("div", "cognitive-header");
  header.appendChild(el("p", "cognitive-muted",
    "Execução #" + viewState.executionId +
    (viewState.correlationId
      ? " · correlação " + viewState.correlationId : "")));
  var actions = el("div", "cognitive-actions");
  var refresh = el("button", "button button--ghost", "Atualizar");
  refresh.type = "button"; refresh.disabled = viewState.busy;
  refresh.addEventListener("click", function () {
    if (controller) { controller.refresh(); }
  });
  actions.appendChild(refresh);
  header.appendChild(actions); region.appendChild(header);
  if (viewState.viewState === "loading") {
    var loading = el("div", "cognitive-skeleton",
      kind === "learning" ? "Carregando aprendizado…"
        : "Carregando evolução…");
    loading.setAttribute("role", "status");
    region.appendChild(loading); return;
  }
  if (viewState.error && !viewState.model) {
    var box = el("div", "alert alert--error");
    box.setAttribute("role", "alert");
    box.appendChild(el("p", null, viewState.error.message));
    region.appendChild(box); return;
  }
  if (viewState.viewState === "empty") {
    region.appendChild(el("p", "cognitive-muted",
      kind === "learning"
        ? "Nenhum sinal ou resultado de aprendizado foi declarado " +
          "para esta execução."
        : "Nenhuma decisão ou adaptação de evolução foi declarada " +
          "para esta execução."));
    return;
  }
  var summary = viewState.summary;
  if (summary) {
    var parts = Object.keys(summary.counts).map(function (c) {
      return summary.counts[c] + " em " +
        window.LlmLearningEvolution.CATEGORIES[c].toLowerCase();
    });
    var text = summary.total + " evento(s) declarado(s): " +
      parts.join(", ") + ".";
    if (summary.confidenceCount) {
      text += " Confiança declarada entre " + summary.confidenceMin +
        " e " + summary.confidenceMax + ".";
    }
    if (summary.truncated) {
      text += " Lista truncada pelo limite de exibição.";
    }
    region.appendChild(el("p", "cognitive-muted", text));
  }
  var layout = el("div", "cognitive-layout");
  var listPanel = el("section", "cognitive-panel");
  listPanel.appendChild(el("h3", null,
    kind === "learning" ? "Sinais e resultados" : "Decisões e adaptações"));
  var groups = el("ol", "cognitive-groups");
  groups.setAttribute("aria-label", "Eventos agrupados por categoria");
  viewState.groups.forEach(function (group) {
    var groupItem = el("li", null);
    var collapsed = Boolean(viewState.collapsedGroups[group.id]);
    var toggle = el("button", "cognitive-group__toggle",
      (collapsed ? "▸ " : "▾ ") + group.label +
      " (" + group.items.length + ")");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.addEventListener("click", function () {
      if (controller) { controller.toggleGroup(group.id); }
    });
    groupItem.appendChild(toggle);
    if (!collapsed) {
      var items = el("ol", "cognitive-items");
      group.items.forEach(function (event) {
        var li = el("li", "cognitive-item");
        var expanded = Boolean(viewState.expandedKeys[event.key]);
        var marks = [];
        if (event.success === true) { marks.push("sucesso declarado"); }
        if (event.success === false) { marks.push("sem sucesso declarado"); }
        if (event.applied === true) { marks.push("aplicada (declarado)"); }
        if (event.riskLevel) { marks.push("risco " + event.riskLevel); }
        var button = el("button", "cognitive-item__button",
          (expanded ? "▾ " : "▸ ") + event.title +
          (marks.length ? " — " + marks.join(", ") : ""));
        button.type = "button";
        button.setAttribute("aria-expanded", String(expanded));
        if (viewState.selectedKey === event.key) {
          button.setAttribute("aria-current", "true");
        }
        button.addEventListener("click", function () {
          if (controller) { controller.toggleEvent(event.key); }
        });
        li.appendChild(button);
        if (expanded && event.description) {
          li.appendChild(el("p", "cognitive-content",
            event.description));
        }
        var time = window.LlmLearningEvolution
          .formatTimestamp(event.timestamp);
        if (time) {
          li.appendChild(el("p", "cognitive-meta", time));
        }
        items.appendChild(li);
      });
      groupItem.appendChild(items);
    }
    groups.appendChild(groupItem);
  });
  listPanel.appendChild(groups);
  layout.appendChild(listPanel);
  layout.appendChild(renderCognitiveDetails(kind, viewState));
  region.appendChild(layout);
}
function renderCognitivePage(section, route, kind) {
  var view = el("div", "cognitive-view");
  view.id = kind + "-view"; view.setAttribute("aria-live", "off");
  section.appendChild(view);
  var controller = kind === "learning"
    ? state.learningView : state.evolutionView;
  var executionId = route.param || state.executionId;
  if (!controller) {
    view.appendChild(el("p", "cognitive-muted",
      "Visualização indisponível nesta implantação."));
    return;
  }
  if (!executionId) {
    controller.load(null); renderCognitiveView(kind); return;
  }
  state.executionId = executionId;
  var current = controller.getState();
  if (current.executionId !== executionId ||
      current.viewState === "idle") {
    controller.load(executionId);
  }
  renderCognitiveView(kind);
}


/* ---------- Execution History (#110) --------------------------------- */
/* Consumes only getExecutions() through the API Client (#103),
   reflects read authorization from #104 and cross-links dashboard
   (#106), trace (#107), memory/knowledge (#108) and learning/
   evolution (#109). Backend owns pagination/sorting/filtering and
   order; while the contract publishes no list endpoint the page
   shows unavailable instead of fabricating history. */
function createHistoryController(config) {
  if (typeof window === "undefined" || !window.LlmHistory) {
    return null;
  }
  return window.LlmHistory.createHistoryController({
    config: config, apiClient: state.apiClient, auth: state.auth,
    onChange: function (viewState) {
      state.historyViewState = viewState;
      if (state.route === "history") { renderHistoryView(); }
    },
  });
}
function historyField(labelText, control) {
  var wrap = el("div", "history-field");
  var label = el("label", null, labelText);
  label.htmlFor = control.id;
  wrap.appendChild(label); wrap.appendChild(control);
  return wrap;
}
function renderHistoryView() {
  var region = document.getElementById("history-view");
  if (!region) { return; }
  region.textContent = "";
  var viewState = state.historyViewState;
  var controller = state.historyView;
  if (!viewState) {
    region.appendChild(el("p", "history-muted",
      "Histórico indisponível nesta implantação."));
    return;
  }
  var criteria = viewState.criteria;
  var form = el("form", "history-filters");
  form.setAttribute("novalidate", "");
  form.setAttribute("aria-label", "Filtros do histórico");
  var searchId = el("input"); searchId.id = "history-search-id";
  searchId.type = "search"; searchId.value = criteria.executionId;
  searchId.placeholder = "Buscar por execution_id";
  form.appendChild(historyField("Identificador", searchId));
  var statusSel = el("select"); statusSel.id = "history-status";
  [["", "Todos os status"]].concat(
    window.LlmHistory.STATUSES.map(function (s) {
      return [s, window.LlmHistory.STATUS_LABELS[s]];
    })).forEach(function (pair) {
      var opt = el("option", null, pair[1]); opt.value = pair[0];
      if (criteria.status === pair[0]) { opt.selected = true; }
      statusSel.appendChild(opt);
    });
  form.appendChild(historyField("Status", statusSel));
  var queryInput = el("input"); queryInput.id = "history-query";
  queryInput.type = "search"; queryInput.value = criteria.query;
  queryInput.disabled = !viewState.supportsQuerySearch;
  queryInput.placeholder = viewState.supportsQuerySearch
    ? "Buscar na consulta" : "Busca por consulta não suportada";
  form.appendChild(historyField("Consulta", queryInput));
  var dateFrom = el("input"); dateFrom.id = "history-date-from";
  dateFrom.type = "date"; dateFrom.value = criteria.dateFrom;
  dateFrom.disabled = !viewState.supportsDateFilter;
  form.appendChild(historyField("De", dateFrom));
  var dateTo = el("input"); dateTo.id = "history-date-to";
  dateTo.type = "date"; dateTo.value = criteria.dateTo;
  dateTo.disabled = !viewState.supportsDateFilter;
  form.appendChild(historyField("Até", dateTo));
  var sortSel = el("select"); sortSel.id = "history-sort";
  [["created_at", "Criação"], ["finished_at", "Conclusão"],
   ["duration_ms", "Duração"], ["status", "Status"]]
    .forEach(function (pair) {
      var opt = el("option", null, pair[1]); opt.value = pair[0];
      if (criteria.sort === pair[0]) { opt.selected = true; }
      sortSel.appendChild(opt);
    });
  form.appendChild(historyField("Ordenar por", sortSel));
  var orderSel = el("select"); orderSel.id = "history-order";
  [["desc", "Decrescente"], ["asc", "Crescente"]]
    .forEach(function (pair) {
      var opt = el("option", null, pair[1]); opt.value = pair[0];
      if (criteria.order === pair[0]) { opt.selected = true; }
      orderSel.appendChild(opt);
    });
  form.appendChild(historyField("Ordem", orderSel));
  var sizeSel = el("select"); sizeSel.id = "history-page-size";
  [5, 10, 20, 50].forEach(function (n) {
    var opt = el("option", null, String(n)); opt.value = String(n);
    if (criteria.pageSize === n) { opt.selected = true; }
    sizeSel.appendChild(opt);
  });
  form.appendChild(historyField("Por página", sizeSel));
  var apply = el("button", "button", "Filtrar");
  apply.type = "submit"; apply.disabled = viewState.busy;
  form.appendChild(apply);
  var refresh = el("button", "button button--ghost", "Atualizar");
  refresh.type = "button"; refresh.disabled = viewState.busy;
  refresh.addEventListener("click", function () {
    if (controller) { controller.refresh(); }
  });
  form.appendChild(refresh);
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!controller) { return; }
    controller.applyFilters({
      executionId: searchId.value, status: statusSel.value,
      query: queryInput.value, dateFrom: dateFrom.value,
      dateTo: dateTo.value, sort: sortSel.value,
      order: orderSel.value, pageSize: Number(sizeSel.value),
    });
  });
  region.appendChild(form);
  if (viewState.viewState === "loading") {
    var loading = el("div", "history-skeleton",
      "Carregando histórico…");
    loading.setAttribute("role", "status");
    region.appendChild(loading); return;
  }
  if (viewState.error && !viewState.model) {
    var box = el("div", "alert alert--error");
    box.setAttribute("role", "alert");
    box.appendChild(el("p", null, viewState.error.message));
    region.appendChild(box); return;
  }
  if (viewState.viewState === "empty") {
    region.appendChild(el("p", "history-muted",
      "Nenhuma execução encontrada para estes critérios."));
    return;
  }
  var model = viewState.model;
  if (!model) { return; }
  region.appendChild(el("p", "history-muted",
    model.total + " execução(ões) declarada(s) · página " +
    model.page + " de " + Math.max(model.totalPages, 1) + "."));
  var list = el("ol", "history-list");
  list.setAttribute("aria-label", "Execuções anteriores");
  var marks = { succeeded: "✓", completed: "✓", failed: "✕",
    running: "●", queued: "○", created: "○",
    cancelled: "■", canceled: "■" };
  model.items.forEach(function (item) {
    var li = el("li", "history-item");
    var head = el("div", "history-item__head");
    head.appendChild(el("span", "history-item__id",
      "#" + item.executionId));
    head.appendChild(el("span", null,
      (marks[item.status] || "?") + " " + item.statusLabel));
    li.appendChild(head);
    var meta = [];
    var when = window.LlmHistory.formatTimestamp(
      item.createdAt || item.startedAt || item.finishedAt);
    if (when) { meta.push(when); }
    var duration = window.LlmHistory.formatDuration(item.durationMs);
    if (duration) { meta.push("duração " + duration); }
    if (item.correlationId) {
      meta.push("correlação " + item.correlationId);
    }
    if (meta.length) {
      li.appendChild(el("p", "history-meta", meta.join(" · ")));
    }
    if (item.querySummary) {
      li.appendChild(el("p", "history-summary",
        "Consulta: " + item.querySummary +
        (item.querySummaryTruncated ? "…" : "")));
    }
    if (item.resultSummary) {
      li.appendChild(el("p", "history-summary",
        "Resultado: " + item.resultSummary +
        (item.resultSummaryTruncated ? "…" : "")));
    }
    var links = el("nav", "history-item__links");
    links.setAttribute("aria-label",
      "Abrir execução " + item.executionId);
    [["execution", "Dashboard"], ["trace", "Trace"],
     ["memory", "Memória"], ["knowledge", "Conhecimento"],
     ["learning", "Aprendizado"], ["evolution", "Evolução"]]
      .forEach(function (pair) {
        var link = el("a", "button button--ghost", pair[1]);
        link.href = item.links[pair[0]];
        links.appendChild(link);
      });
    li.appendChild(links);
    list.appendChild(li);
  });
  region.appendChild(list);
  var pagination = el("nav", "history-pagination");
  pagination.setAttribute("aria-label", "Paginação do histórico");
  var previous = el("button", "button button--ghost", "Anterior");
  previous.type = "button";
  previous.disabled = viewState.busy || !model.hasPrevious;
  previous.addEventListener("click", function () {
    if (controller) { controller.previousPage(); }
  });
  var next = el("button", "button button--ghost", "Próxima");
  next.type = "button";
  next.disabled = viewState.busy || !model.hasNext;
  next.addEventListener("click", function () {
    if (controller) { controller.nextPage(); }
  });
  pagination.appendChild(previous);
  pagination.appendChild(el("span", null,
    "Página " + model.page + " / " + Math.max(model.totalPages, 1)));
  pagination.appendChild(next);
  region.appendChild(pagination);
}
function renderHistoryPage(section) {
  var view = el("div", "history-view");
  view.id = "history-view"; view.setAttribute("aria-live", "off");
  section.appendChild(view);
  if (!state.historyView) {
    view.appendChild(el("p", "history-muted",
      "Histórico indisponível nesta implantação."));
    return;
  }
  if (state.historyViewState &&
      state.historyViewState.viewState === "idle") {
    state.historyView.load();
  }
  renderHistoryView();
}

/* ---------- Cognitive Dashboard (#116) -------------------------------- */
/* Consolidated read-only view over API Client (#103) models only.
   Detailed views keep ownership; summaries use declared fields,
   partial sections are named, and rendering is textContent only. */

function createCognitiveDashboardController(config) {
  if (typeof window === "undefined" ||
      !window.LlmCognitiveDashboard) {
    return null;
  }
  return window.LlmCognitiveDashboard
    .createCognitiveDashboardController({
      config: config,
      apiClient: state.apiClient,
      auth: state.auth,
      onChange: function (dashboardState) {
        state.cognitiveDashboardState = dashboardState;
        if (dashboardState.executionId) {
          state.executionId = dashboardState.executionId;
        }
        if (state.route === "cognitive") {
          renderCognitiveDashboard();
        }
      },
    });
}

function cognitivePanel(title, wide) {
  var panel = el("section",
    "cognitive-panel" + (wide ? " cognitive-panel--wide" : ""));
  panel.appendChild(el("h2", null, title));
  return panel;
}

function cognitiveMeta(panel, rows) {
  var list = el("dl", "cognitive-meta");
  rows.forEach(function (row) {
    if (row[1] === null || row[1] === undefined || row[1] === "") {
      return;
    }
    var wrap = el("div", "cognitive-meta__row");
    wrap.appendChild(el("dt", null, row[0]));
    wrap.appendChild(el("dd", null, String(row[1])));
    list.appendChild(wrap);
  });
  if (list.childNodes.length) { panel.appendChild(list); }
}

function cognitiveStageLine(stage) {
  var line = el("p", "cognitive-status");
  var mark = el("span", "cognitive-mark", stage.mark);
  mark.setAttribute("aria-hidden", "true");
  line.appendChild(mark);
  line.appendChild(el("span", null,
    stage.label + ": " + stage.stateLabel));
  return line;
}

function cognitiveUnavailable(panel, section, dashboardState) {
  var error = dashboardState.sectionErrors[section];
  panel.appendChild(el("p", "cognitive-muted", error
    ? "Indisponível nesta atualização: " + error.message
    : "Sem dados declarados pela API para esta seção."));
}

function renderCognitiveDashboard() {
  var region = document.getElementById("cognitive-dashboard-region");
  if (!region || !state.cognitiveDashboardState) { return; }
  var ds = state.cognitiveDashboardState;
  var summary = ds.summary;
  region.textContent = "";

  var actions = el("div", "cognitive-dashboard__actions");
  var refresh = el("button", "button",
    ds.busy ? "Atualizando…" : "Atualizar agora");
  refresh.type = "button";
  refresh.disabled = !ds.canRefresh;
  refresh.addEventListener("click", function () {
    if (state.cognitiveDashboard) {
      state.cognitiveDashboard.refresh();
    }
  });
  actions.appendChild(refresh);
  if (ds.polling.active) {
    actions.appendChild(el("span", null,
      "Atualização automática limitada ativa."));
  }
  if (ds.polling.exhausted) {
    actions.appendChild(el("span", null,
      "Atualização automática encerrada; use Atualizar agora."));
  }
  region.appendChild(actions);

  if (ds.viewState === "idle") {
    region.appendChild(el("p", null,
      "Nenhuma execução selecionada. Faça uma consulta ou abra " +
      "uma execução pelo histórico."));
    var queryLink = el("a", "button button--ghost", "Ir para Consulta");
    queryLink.href = "#/query";
    region.appendChild(queryLink);
    return;
  }
  if (ds.viewState === "loading" && !summary.execution) {
    var loading = el("p", null, "Carregando dashboard cognitivo…");
    loading.setAttribute("role", "status");
    loading.setAttribute("aria-live", "polite");
    loading.setAttribute("aria-busy", "true");
    region.appendChild(loading);
    return;
  }
  if ((ds.viewState === "error" || ds.viewState === "unavailable") &&
      ds.error && !summary.execution) {
    var alert = el("p", "alert alert--error", ds.error.message);
    alert.setAttribute("role", "alert");
    region.appendChild(alert);
    if (ds.error.correlationId) {
      region.appendChild(el("p", null,
        "correlation_id: " + ds.error.correlationId));
    }
    return;
  }
  if (!summary.execution) { return; }
  if (ds.viewState === "partial") {
    var partial = el("p", "alert alert--warning",
      "Dashboard parcial: algumas seções não puderam ser " +
      "atualizadas (" + ds.partialSections.join(", ") +
      "). Os demais dados são os declarados pela API.");
    partial.setAttribute("role", "status");
    region.appendChild(partial);
  }

  var grid = el("div", "cognitive-dashboard__grid");
  region.appendChild(grid);
  var execution = summary.execution;
  var lib = window.LlmCognitiveDashboard;

  var executionPanel = cognitivePanel("Resumo da execução", true);
  var statusLine = el("p", "cognitive-status");
  statusLine.setAttribute("role", "status");
  statusLine.setAttribute("aria-live", "polite");
  var statusMark = el("span", "cognitive-mark",
    execution.status.mark);
  statusMark.setAttribute("data-tone", execution.status.tone);
  statusMark.setAttribute("aria-hidden", "true");
  statusLine.appendChild(statusMark);
  statusLine.appendChild(el("span", null,
    "Execução #" + execution.executionId + " — " +
    execution.status.label));
  executionPanel.appendChild(statusLine);
  cognitiveMeta(executionPanel, [
    ["Criada em", lib.formatTimestamp(execution.createdAt)],
    ["Iniciada em", lib.formatTimestamp(execution.startedAt)],
    ["Finalizada em", lib.formatTimestamp(execution.finishedAt)],
    ["Duração declarada", lib.formatDuration(execution.durationMs)],
    ["correlation_id", execution.correlationId],
    ["Código do erro", execution.errorCode],
    ["Última atualização",
     lib.formatTimestamp(ds.lastUpdatedAt)],
  ]);
  var lifecycle = el("ol", "cognitive-lifecycle");
  lifecycle.setAttribute("aria-label", "Ciclo de vida da execução");
  summary.lifecycle.forEach(function (step) {
    var item = el("li", "cognitive-stage");
    item.setAttribute("data-state", step.state);
    item.textContent = step.label + " (" + step.state + ")";
    lifecycle.appendChild(item);
  });
  executionPanel.appendChild(lifecycle);
  grid.appendChild(executionPanel);

  var pipelinePanel = cognitivePanel("Pipeline cognitivo", true);
  if (summary.stages.length) {
    if (summary.progress) {
      var progressLabel = el("p", null, summary.progress.label);
      progressLabel.id = "cognitive-progress-label";
      pipelinePanel.appendChild(progressLabel);
      var progress = document.createElement("progress");
      progress.className = "cognitive-progress";
      progress.max = summary.progress.total;
      progress.value = summary.progress.completed;
      progress.setAttribute("aria-labelledby",
        "cognitive-progress-label");
      pipelinePanel.appendChild(progress);
    }
    var pipeline = el("ol", "cognitive-pipeline");
    pipeline.setAttribute("aria-label", "Etapas cognitivas");
    summary.stages.forEach(function (stage) {
      var item = el("li", "cognitive-stage");
      item.setAttribute("data-state", stage.state);
      var mark = el("span", "cognitive-mark", stage.mark);
      mark.setAttribute("aria-hidden", "true");
      item.appendChild(mark);
      item.appendChild(el("span", null,
        stage.label + " (" + stage.stateLabel + ")"));
      pipeline.appendChild(item);
    });
    pipelinePanel.appendChild(pipeline);
  } else {
    cognitiveUnavailable(pipelinePanel, "cognitive", ds);
  }
  grid.appendChild(pipelinePanel);

  var statePanel = cognitivePanel("Estado cognitivo");
  if (summary.activeStage) {
    statePanel.appendChild(el("p", null,
      "Etapa ativa declarada: " + summary.activeStage.label));
  } else {
    statePanel.appendChild(el("p", "cognitive-muted",
      "Nenhuma etapa ativa declarada."));
  }
  ["reasoning", "planning", "execution", "evaluation", "learning",
   "evolution", "adaptation"].forEach(function (id) {
    var stage = summary.stageById[id];
    if (stage) { statePanel.appendChild(cognitiveStageLine(stage)); }
  });
  if (summary.trace && summary.trace.transitions.length) {
    statePanel.appendChild(el("h3", null,
      "Transições declaradas no trace"));
    var transitions = el("ol", "cognitive-transitions");
    summary.trace.transitions.forEach(function (transition) {
      transitions.appendChild(el("li", null,
        transition.stageLabel + ": " + transition.stateLabel +
        (transition.timestamp
          ? " — " + (lib.formatTimestamp(transition.timestamp) ||
                     transition.timestamp)
          : "")));
    });
    statePanel.appendChild(transitions);
  }
  grid.appendChild(statePanel);

  var answerPanel = cognitivePanel("Resposta final");
  if (summary.answer) {
    answerPanel.appendChild(el("div", "cognitive-answer",
      summary.answer));
  } else if (execution.status.status === "completed") {
    answerPanel.appendChild(el("p", "cognitive-muted",
      "A API não declarou uma resposta final para esta execução."));
  } else if (execution.status.terminal) {
    answerPanel.appendChild(el("p", "cognitive-muted",
      "Execução encerrada sem resposta final declarada."));
  } else {
    answerPanel.appendChild(el("p", "cognitive-muted",
      "Resposta ainda não declarada pela API."));
  }
  grid.appendChild(answerPanel);

  function countPanel(title, section, body) {
    var panel = cognitivePanel(title);
    if (body) { body(panel); }
    else { cognitiveUnavailable(panel, section, ds); }
    grid.appendChild(panel);
    return panel;
  }
  countPanel("Trace cognitivo", "trace", summary.trace
    ? function (panel) {
        cognitiveMeta(panel, [
          ["Eventos declarados", summary.trace.events],
          ["Erros declarados", summary.trace.errors],
          ["Métricas declaradas", summary.trace.metrics],
        ]);
      } : null);
  countPanel("Memória", "memory", summary.memory
    ? function (panel) {
        panel.appendChild(el("p", "cognitive-count",
          String(summary.memory.total)));
        panel.appendChild(el("p", null,
          "memórias declaradas para esta execução"));
      } : null);
  countPanel("Conhecimento", "knowledge", summary.knowledge
    ? function (panel) {
        panel.appendChild(el("p", "cognitive-count",
          String(summary.knowledge.total)));
        panel.appendChild(el("p", null,
          "fontes declaradas para esta execução"));
      } : null);
  countPanel("Aprendizado", "learning", summary.learning
    ? function (panel) {
        cognitiveMeta(panel, [
          ["Sinais declarados", summary.learning.signals],
          ["Resultados declarados", summary.learning.outcomes],
        ]);
      } : null);
  countPanel("Evolução e adaptação", "evolution", summary.evolution
    ? function (panel) {
        cognitiveMeta(panel, [
          ["Decisões declaradas", summary.evolution.decisions],
          ["Adaptações declaradas", summary.evolution.adaptations],
          ["Adaptações aplicadas declaradas",
           summary.evolution.appliedAdaptations],
        ]);
      } : null);

  var performancePanel = cognitivePanel("Performance declarada");
  cognitiveMeta(performancePanel, [
    ["Duração da execução",
     lib.formatDuration(summary.performance.durationMs)],
  ]);
  if (summary.performance.stageDurations.length) {
    cognitiveMeta(performancePanel,
      summary.performance.stageDurations.map(function (stage) {
        return ["Duração — " + stage.label,
                lib.formatDuration(stage.durationMs)];
      }));
  }
  if (summary.performance.metrics.length) {
    cognitiveMeta(performancePanel,
      summary.performance.metrics.map(function (metric) {
        return [metric.name,
                String(metric.value) +
                (metric.unit ? " " + metric.unit : "")];
      }));
  }
  if (!summary.performance.stageDurations.length &&
      !summary.performance.metrics.length &&
      summary.performance.durationMs === null) {
    performancePanel.appendChild(el("p", "cognitive-muted",
      "Sem métricas de performance declaradas pela API."));
  }
  grid.appendChild(performancePanel);

  var systemPanel = cognitivePanel("Status do sistema");
  if (summary.systemStatus && summary.systemStatus.status) {
    cognitiveMeta(systemPanel, [
      ["Status declarado", summary.systemStatus.status],
      ["Aplicação", summary.systemStatus.app],
      ["Versão", summary.systemStatus.version],
      ["Ambiente", summary.systemStatus.environment],
    ]);
  } else {
    cognitiveUnavailable(systemPanel, "systemStatus", ds);
  }
  grid.appendChild(systemPanel);

  var navPanel = cognitivePanel("Detalhes e navegação", true);
  var nav = el("ul", "cognitive-navigation");
  ds.navigation.forEach(function (link) {
    var item = el("li", null);
    var anchor = el("a", null, link.label);
    anchor.href = link.href;
    anchor.setAttribute("aria-label",
      link.label + " da execução " + execution.executionId);
    item.appendChild(anchor);
    nav.appendChild(item);
  });
  navPanel.appendChild(nav);
  grid.appendChild(navPanel);
}

function renderCognitiveDashboardPage(section, route) {
  var region = el("div", "cognitive-dashboard");
  region.id = "cognitive-dashboard-region";
  section.appendChild(region);
  if (!state.cognitiveDashboard) {
    region.appendChild(el("p", null,
      "Dashboard cognitivo indisponível nesta implantação."));
    return;
  }
  var executionId = route.param || state.executionId;
  if (!executionId) {
    state.cognitiveDashboard.load(null);
    renderCognitiveDashboard();
    return;
  }
  state.executionId = executionId;
  var current = state.cognitiveDashboard.getState();
  if (current.executionId !== executionId ||
      current.viewState === "idle") {
    state.cognitiveDashboard.load(executionId);
  } else if (current.summary.execution &&
             current.summary.execution.status.nonTerminal &&
             !current.busy) {
    state.cognitiveDashboard.refresh();
  }
  renderCognitiveDashboard();
}

/* ---------- Rendering -------------------------------------------------- */

/* Consumes only apiClient.getSystemStatus() (public GET /health in
   the #103 contract). Components/metrics/incidents render only when
   declared by the backend and the session has the read scope. */

function createSystemStatusController(config) {
  if (typeof window === "undefined" || !window.LlmSystemStatus) {
    return null;
  }
  return window.LlmSystemStatus.createSystemStatusController({
    config: config,
    apiClient: state.apiClient,
    auth: state.auth,
    onChange: function (viewState) {
      state.systemStatusViewState = viewState;
      if (state.route === "system-status") { renderSystemStatusView(); }
    },
  });
}

function formatStatusTimestamp(value) {
  if (!value) { return null; }
  var date = new Date(value);
  return Number.isNaN(date.getTime()) ? value
    : date.toLocaleString("pt-BR");
}

function renderSystemStatusView() {
  var region = document.getElementById("system-status-region");
  if (!region || !state.systemStatusViewState) { return; }
  var vs = state.systemStatusViewState;
  region.textContent = "";
  var actions = el("div", "system-status__actions");
  var refresh = el("button", "button", vs.refreshing
    ? "Atualizando…" : "Atualizar agora");
  refresh.type = "button";
  refresh.disabled = vs.refreshing;
  refresh.addEventListener("click", function () {
    if (state.systemStatusView) { state.systemStatusView.refresh(); }
  });
  actions.appendChild(refresh);
  if (vs.autoRefreshActive) {
    actions.appendChild(el("span", null,
      "Atualização automática limitada ativa."));
  }
  region.appendChild(actions);

  if (vs.viewState === "loading" && !vs.model) {
    var loading = el("p", null, "Verificando o status do sistema…");
    loading.setAttribute("role", "status");
    loading.setAttribute("aria-live", "polite");
    loading.setAttribute("aria-busy", "true");
    region.appendChild(loading);
    return;
  }
  if ((vs.viewState === "error" || vs.viewState === "unavailable") &&
      vs.error) {
    var alert = el("p", "alert alert--error", vs.error.message);
    alert.setAttribute("role", "alert");
    region.appendChild(alert);
    if (vs.error.correlationId) {
      region.appendChild(el("p", null,
        "correlation_id: " + vs.error.correlationId));
    }
    return;
  }
  if (!vs.model) { return; }
  var model = vs.model;
  if (vs.viewState === "partial") {
    var partial = el("p", "alert alert--warning",
      "Status parcial: exibindo a última verificação bem-sucedida" +
      (vs.error ? " (" + vs.error.message + ")" : "."));
    partial.setAttribute("role", "status");
    region.appendChild(partial);
  }
  var summary = el("div", "system-status__summary");
  var overall = el("p", "system-status__overall");
  overall.setAttribute("role", "status");
  overall.setAttribute("aria-live", "polite");
  var mark = el("span", "system-status__mark", model.overall.mark);
  mark.setAttribute("data-tone", model.overall.tone);
  mark.setAttribute("aria-hidden", "true");
  overall.appendChild(mark);
  overall.appendChild(el("span", null, model.overall.label));
  summary.appendChild(overall);
  var checked = formatStatusTimestamp(vs.lastCheckedAt);
  if (checked) {
    summary.appendChild(el("p", null,
      "Última verificação: " + checked));
  }
  region.appendChild(summary);

  var meta = el("dl", "system-status__meta");
  [["Aplicação", model.app], ["Versão", model.version],
   ["Ambiente", model.environment]].forEach(function (pair) {
    if (!pair[1]) { return; }
    var wrap = el("div", null);
    wrap.appendChild(el("dt", null, pair[0]));
    wrap.appendChild(el("dd", null, pair[1]));
    meta.appendChild(wrap);
  });
  if (meta.childNodes.length) { region.appendChild(meta); }

  if (!model.detailsVisible) {
    region.appendChild(el("p", null,
      "Detalhes de componentes e métricas requerem permissão de " +
      "leitura declarada pelo backend."));
    return;
  }
  if (model.components && model.components.items.length) {
    region.appendChild(el("h2", null, "Componentes"));
    var list = el("ul", "system-status__components");
    model.components.items.forEach(function (component) {
      var item = el("li", "system-status__component");
      item.appendChild(el("span", "system-status__component-name",
        component.label));
      var status = el("span", "system-status__component-status");
      var cmark = el("span", "system-status__mark", component.mark);
      cmark.setAttribute("data-tone", component.tone);
      cmark.setAttribute("aria-hidden", "true");
      status.appendChild(cmark);
      status.appendChild(el("span", null, component.statusLabel));
      item.appendChild(status);
      if (component.detail) {
        item.appendChild(el("span", null, component.detail));
      }
      list.appendChild(item);
    });
    region.appendChild(list);
    if (model.components.truncated) {
      region.appendChild(el("p", null,
        "Lista de componentes truncada pela interface."));
    }
  }
  if (model.metrics) {
    region.appendChild(el("h2", null, "Métricas declaradas"));
    var metrics = el("div", "system-status__metrics");
    [["Latência da API (ms)", model.metrics.apiLatencyMs],
     ["Uptime (s)", model.metrics.uptimeSeconds],
     ["Execuções ativas", model.metrics.activeExecutions],
     ["Falhas recentes", model.metrics.recentFailures],
     ["Execuções totais", model.metrics.totalExecutions],
     ["Disponibilidade", model.metrics.availability]
    ].forEach(function (pair) {
      if (pair[1] === null || pair[1] === undefined) { return; }
      var card = el("div", "system-status__metric");
      card.appendChild(el("p", "system-status__metric-value",
        String(pair[1])));
      card.appendChild(el("p", null, pair[0]));
      metrics.appendChild(card);
    });
    if (metrics.childNodes.length) { region.appendChild(metrics); }
  }
  if (model.incidents && model.incidents.length) {
    region.appendChild(el("h2", null, "Incidentes declarados"));
    var incidents = el("ul", null);
    model.incidents.forEach(function (incident) {
      incidents.appendChild(el("li", null,
        incident.title + " — " + incident.statusLabel));
    });
    region.appendChild(incidents);
  }
  if (model.observability && model.observability.length) {
    region.appendChild(el("h2", null, "Observabilidade declarada"));
    var obs = el("dl", "system-status__meta");
    model.observability.forEach(function (row) {
      var wrap = el("div", null);
      wrap.appendChild(el("dt", null, row.key));
      wrap.appendChild(el("dd", null, row.value));
      obs.appendChild(wrap);
    });
    region.appendChild(obs);
  }
}

function renderSystemStatusPage(section) {
  var region = el("div", "system-status");
  region.id = "system-status-region";
  section.appendChild(region);
  if (!state.systemStatusView) {
    region.appendChild(el("p", null,
      "Status indisponível nesta interface."));
    return;
  }
  if (state.systemStatusView.getState().viewState === "idle") {
    state.systemStatusView.load();
  }
  renderSystemStatusView();
}

/* ---------- Rendering -------------------------------------------------- */


function renderLoginForm() {
  var form = document.createElement("form");
  form.className = "auth-form";
  form.setAttribute("novalidate", "");
  var authState = state.authState || {};
  if (authState.error) {
    var error = document.createElement("p");
    error.className = "alert alert--error";
    error.setAttribute("role", "alert");
    error.textContent = authState.error;
    form.appendChild(error);
  }
  var busy = authState.status === "authenticating" ||
    authState.status === "initializing";
  if (state.config.authMode === "api-key") {
    var label = document.createElement("label");
    label.htmlFor = "auth-api-key";
    label.textContent = "Chave de acesso";
    var input = document.createElement("input");
    input.id = "auth-api-key";
    input.name = "api-key";
    input.type = "password";
    input.autocomplete = "off";
    input.required = true;
    input.disabled = busy;
    input.setAttribute("aria-describedby", "auth-api-key-help");
    var help = document.createElement("p");
    help.id = "auth-api-key-help";
    help.textContent = "A chave fica só na memória desta aba e é " +
      "apagada ao sair ou quando a sessão expira.";
    form.appendChild(label);
    form.appendChild(input);
    form.appendChild(help);
  } else {
    var note = document.createElement("p");
    note.textContent = state.config.authMode === "oidc"
      ? "Você será redirecionado ao provedor de identidade."
      : "A sessão é gerenciada pelo servidor; nenhuma credencial " +
        "fica armazenada nesta interface.";
    form.appendChild(note);
  }
  var submit = document.createElement("button");
  submit.className = "button";
  submit.type = "submit";
  submit.disabled = busy;
  submit.textContent = busy ? "Entrando…" : "Entrar";
  form.appendChild(submit);
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!state.auth) { return; }
    var inputEl = document.getElementById("auth-api-key");
    var payload = inputEl ? { apiKey: inputEl.value } : {};
    if (inputEl) { inputEl.value = ""; }
    setLoading(true);
    state.auth.login(payload).then(function (next) {
      setLoading(false);
      if (next.authenticated) {
        window.location.hash =
          "#/" + state.auth.consumeReturnRoute(DEFAULT_ROUTE);
      } else {
        renderPage({ name: "login", fallback: false });
      }
    });
  });
  return form;
}

function renderPage(route) {
  var container = document.getElementById("page-container");
  if (!container) { return; }
  container.textContent = "";

  var section = document.createElement("section");
  section.className = "card";
  var heading = document.createElement("h1");
  heading.id = "page-title";
  var paragraph = document.createElement("p");

  if (route.name === "not-found") {
    heading.textContent = "Página não encontrada";
    paragraph.textContent =
      "A rota solicitada não existe. Use a navegação principal para " +
      "voltar a Consulta, Execução, Histórico ou Status do sistema.";
    document.title = "Página não encontrada — " + state.config.appName;
  } else {
    var page = ROUTES[route.name];
    heading.textContent = page.heading;
    paragraph.textContent = page.body;
    document.title = page.title + " — " + state.config.appName;
  }
  section.setAttribute("aria-labelledby", "page-title");
  var surfaceStates = {
    query: state.queryState && state.queryState.status,
    execution: state.executionDashboardState &&
      state.executionDashboardState.viewState,
    trace: state.traceViewState && state.traceViewState.viewState,
    memory: state.memoryViewState && state.memoryViewState.viewState,
    knowledge: state.knowledgeViewState &&
      state.knowledgeViewState.viewState,
    learning: state.learningViewState &&
      state.learningViewState.viewState,
    evolution: state.evolutionViewState &&
      state.evolutionViewState.viewState,
    history: state.historyViewState &&
      state.historyViewState.viewState,
    cognitive: state.cognitiveDashboardState &&
      state.cognitiveDashboardState.viewState,
  };
  if (Object.prototype.hasOwnProperty.call(surfaceStates, route.name)) {
    var uiState = uiStateForView(surfaceStates[route.name] || "idle");
    section.setAttribute("data-ui-state", uiState);
    section.setAttribute("aria-busy",
      String(uiState === "loading" || uiState === "retry"));
  }
  section.appendChild(heading);
  section.appendChild(paragraph);
  if (route.name === "login") {
    section.appendChild(renderLoginForm());
  }
  if (route.name === "query") {
    renderQueryPage(section);
  }
  if (route.name === "execution") {
    renderExecutionPage(section, route);
  }
  if (route.name === "trace") {
    renderTracePage(section, route);
  }
  if (route.name === "memory" || route.name === "knowledge") {
    renderRetrievalPage(section, route, route.name);
  }
  if (route.name === "learning" || route.name === "evolution") {
    renderCognitivePage(section, route, route.name);
  }
  if (route.name === "history") {
    renderHistoryPage(section);
  }
  if (route.name === "cognitive") {
    renderCognitiveDashboardPage(section, route);
  }
  if (route.name === "system-status") {
    renderSystemStatusPage(section);
  }
  if (route.name === "unauthorized" || route.name === "forbidden") {
    var action = document.createElement("a");
    action.className = "button";
    action.href = route.name === "unauthorized"
      ? "#/login" : "#/system-status";
    action.textContent = route.name === "unauthorized"
      ? "Ir para o login" : "Ver status do sistema";
    section.appendChild(action);
  }
  container.appendChild(section);

  // Active route state: aria-current, not color alone.
  var links = document.querySelectorAll("[data-route]");
  links.forEach(function (link) {
    if (link.getAttribute("data-route") === route.name) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });
  state.route = route.name;
}

function onRouteChange(focusMain) {
  if (state.route === "system-status" && state.systemStatusView &&
      resolveRoute(window.location.hash).name !== "system-status") {
    state.systemStatusView.stop();
  }
  var route = resolveRoute(window.location.hash);
  if (state.route === "cognitive" && route.name !== "cognitive" &&
      state.cognitiveDashboard) {
    state.cognitiveDashboard.stop();
  }
  if (state.route === "execution" && route.name !== "execution" &&
      state.executionDashboard) {
    /* Polling never continues after leaving the dashboard. */
    state.executionDashboard.stop();
  }
  if (state.route === "trace" && route.name !== "trace" &&
      state.traceView) {
    state.traceView.stop();
  }
  if (state.flow) {
    state.flow.enterRoute(route.name, route.param || state.executionId);
    state.flowState = state.flow.getState();
  }
  if (state.auth && route.name !== "not-found") {
    var guard = state.auth.guardRoute(route.name);
    if (!guard.allowed) {
      if (state.flow) {
        state.flow.noteInterruption(
          guard.redirect === "login" ? "authentication" : "authorization",
          route.name, route.param || state.executionId);
        state.flowState = state.flow.getState();
      }
      var target = guard.redirect === "login" &&
        state.auth.getState().status === "expired"
        ? "unauthorized" : guard.redirect;
      if (window.location.hash !== "#/" + target) {
        history.replaceState(null, "", "#/" + target);
      }
      route = { name: target, fallback: false };
    }
  }
  if (route.fallback) {
    // Fallback route: normalize empty hash to the default page.
    history.replaceState(null, "", "#/" + DEFAULT_ROUTE);
  }
  renderPage(route);
  setNavOpen(false);
  if (focusMain) {
    var main = document.getElementById("main-content");
    if (main) { main.focus({ preventScroll: true }); }
  }
}

/* ---------- Error boundary --------------------------------------------- */

function installErrorBoundary() {
  if (window.LlmStates &&
      window.LlmStates.installGlobalErrorBoundary(
        function (descriptor) {
          noteUiError({ kind: descriptor.category });
          showAlert("error",
            descriptor.title + ". " + descriptor.message);
          setGlobalStatus("error", "Erro na interface");
          setLoading(false);
        })) {
    return;
  }
  window.addEventListener("error", function () {
    // Safe message only: no stack, no internal detail, no user data.
    showAlert("error",
      "Algo deu errado na interface. Recarregue a página; se persistir, " +
      "avise o suporte informando o horário.");
    setGlobalStatus("error", "Erro na interface");
    setLoading(false);
  });
  window.addEventListener("unhandledrejection", function () {
    showAlert("error",
      "Uma operação da interface falhou. Tente novamente.");
    setLoading(false);
  });
}

/* ---------- Initialization --------------------------------------------- */

function applyConfig(config) {
  state.config = config;
  state.auth = createAuthManager(config);
  state.uiStates = createUiStatesLayer(config);
  state.uiStateSnapshot = state.uiStates
    ? state.uiStates.getState() : null;
  state.telemetry = createTelemetryController(config);
  state.apiClient = createShellApiClient(config);
  if (state.telemetry) {
    state.telemetry.measureStartup();
    state.telemetry.collectWebVitals();
    state.telemetry.collectResources();
    state.telemetry.observeWebVitals();
  }
  state.query = createQueryController(config);
  state.queryState = state.query ? state.query.getState() : null;
  state.executionDashboard =
    createExecutionDashboardController(config);
  state.executionDashboardState = state.executionDashboard
    ? state.executionDashboard.getState() : null;
  state.traceView = createTraceController(config);
  state.traceViewState = state.traceView
    ? state.traceView.getState() : null;
  state.memoryView = createRetrievalController("memory", config);
  state.memoryViewState = state.memoryView
    ? state.memoryView.getState() : null;
  state.knowledgeView = createRetrievalController("knowledge", config);
  state.knowledgeViewState = state.knowledgeView
    ? state.knowledgeView.getState() : null;
  state.learningView = createCognitiveController("learning", config);
  state.learningViewState = state.learningView
    ? state.learningView.getState() : null;
  state.evolutionView = createCognitiveController("evolution", config);
  state.evolutionViewState = state.evolutionView
    ? state.evolutionView.getState() : null;
  state.historyView = createHistoryController(config);
  state.historyViewState = state.historyView
    ? state.historyView.getState() : null;
  state.systemStatusView = createSystemStatusController(config);
  state.systemStatusViewState = state.systemStatusView
    ? state.systemStatusView.getState() : null;
  state.cognitiveDashboard =
    createCognitiveDashboardController(config);
  state.cognitiveDashboardState = state.cognitiveDashboard
    ? state.cognitiveDashboard.getState() : null;
  /* End-to-end flow (#117): context preservation only; views and
     the API Client keep owning data and communication. */
  state.flow = typeof window !== "undefined" && window.LlmE2eFlow
    ? window.LlmE2eFlow.createFlowController({
        maxRetryAttempts: config.flowMaxRetryAttempts,
        queryContextMaxLength: config.flowQueryContextMaxLength,
      }) : null;
  state.flowState = state.flow ? state.flow.getState() : null;
  var name = document.getElementById("app-name");
  if (name) { name.textContent = config.appName; }
  var badge = document.getElementById("environment-badge");
  if (badge) { badge.textContent = config.environment; }
}

function init() {
  installErrorBoundary();

  var toggle = document.getElementById("nav-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      setNavOpen(!state.navOpen);
    });
  }
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      setNavOpen(false);
      showAlert("error", null);
      showAlert("notification", null);
    }
  });
  ["error", "notification"].forEach(function (kind) {
    var dismiss = document.getElementById("global-" + kind + "-dismiss");
    if (dismiss) {
      dismiss.addEventListener("click", function () {
        showAlert(kind, null);
      });
    }
  });
  window.addEventListener("hashchange", function () {
    onRouteChange(true);
  });

  setLoading(true);
  setGlobalStatus("neutral", "Carregando configuração…");
  return loadConfig()
    .then(function (config) {
      applyConfig(config);
      setGlobalStatus("neutral", "Verificando sessão…");
      return state.auth ? state.auth.restore() : null;
    })
    .then(function () {
      onRouteChange(false);
      setGlobalStatus("success", "Aplicação pronta");
    })
    .catch(function () {
      // Invalid (e.g. secret-bearing) config: fail closed, generic text.
      applyConfig(DEFAULT_CONFIG);
      onRouteChange(false);
      showAlert("error",
        "Configuração da interface inválida; valores padrão aplicados.");
      setGlobalStatus("warning", "Configuração padrão em uso");
    })
    .then(function () { setLoading(false); });
}

if (typeof document !== "undefined" && document.getElementById("app-shell")) {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
}

/* Exported for component/navigation tests under Node; inert in browsers. */
if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    DEFAULT_CONFIG: DEFAULT_CONFIG,
    ROUTES: ROUTES,
    DEFAULT_ROUTE: DEFAULT_ROUTE,
    validateConfig: validateConfig,
    resolveRoute: resolveRoute,
    createShellApiClient: createShellApiClient,
    createAuthManager: createAuthManager,
    createQueryController: createQueryController,
    createExecutionDashboardController:
      createExecutionDashboardController,
    createTraceController: createTraceController,
    createRetrievalController: createRetrievalController,
    createCognitiveController: createCognitiveController,
    createHistoryController: createHistoryController,
    createSystemStatusController: createSystemStatusController,
    createUiStatesLayer: createUiStatesLayer,
    mapUiError: mapUiError,
    renderUiState: renderUiState,
    uiStateForView: uiStateForView,
    createTelemetryController: createTelemetryController,
    createCognitiveDashboardController:
      createCognitiveDashboardController,
  };
}
