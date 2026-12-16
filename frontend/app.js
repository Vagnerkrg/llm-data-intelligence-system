/* Application Shell (#102) + Authentication & Authorization UI (#104).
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
  auth: null,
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
      onLoadingChange: function (event) {
        setLoading(event.loading);
      },
      onError: function (error) {
        showAlert("error", error.message);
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
  section.appendChild(heading);
  section.appendChild(paragraph);
  if (route.name === "login") {
    section.appendChild(renderLoginForm());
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
  var route = resolveRoute(window.location.hash);
  if (state.auth && route.name !== "not-found") {
    var guard = state.auth.guardRoute(route.name);
    if (!guard.allowed) {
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
  };
}
