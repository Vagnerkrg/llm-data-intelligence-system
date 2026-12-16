/* Application Shell — issue #102.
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
    body: "Faça uma pergunta em linguagem natural sobre os seus dados. " +
      "Esta página é um placeholder do Application Shell; o formulário " +
      "de consulta chega em issue própria.",
  },
  "execution": {
    title: "Execução",
    heading: "Execução",
    body: "Acompanhe o andamento de uma execução e os estágios do " +
      "pipeline cognitivo. Placeholder do Application Shell.",
  },
  "history": {
    title: "Histórico",
    heading: "Histórico",
    body: "Execuções anteriores e seus resultados aparecerão aqui. " +
      "Placeholder do Application Shell.",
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
  var name = String(hash || "").replace(/^#\/?/, "").split(/[/?]/)[0];
  if (!name) { return { name: DEFAULT_ROUTE, fallback: true }; }
  if (Object.prototype.hasOwnProperty.call(ROUTES, name)) {
    return { name: name, fallback: false };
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
  authState: null,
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

/* ---------- API Client integration (#103) ------------------------------ */
/* Components/pages use state.apiClient; they never call fetch directly.
   Authentication is session-based (same-origin cookie) in this shell, so
   no credential is created, stored or rendered here. Authorization state
   stays unknown until a future auth issue supplies it; backend remains
   authoritative and 401/403 are mapped by the client. */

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
    authProvider: {
      getAuthState: function () { return state.authState; },
    },
    hooks: {
      onLoadingChange: function (event) {
        setLoading(event.loading);
      },
      onError: function (error) {
        showAlert("error", error.message);
        setGlobalStatus("error", "Erro ao comunicar com a API");
      },
      onAuthenticationError: function () {
        state.authState = { authenticated: false };
      },
    },
  });
}

/* ---------- Rendering -------------------------------------------------- */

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
  section.appendChild(heading);
  section.appendChild(paragraph);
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
  var route = resolveRoute(window.location.hash);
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
  state.apiClient = createShellApiClient(config);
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
  };
}
