/* Authentication & Authorization UI — issue #104.
 *
 * Vanilla, dependency-free auth state layer over the Application Shell
 * (#102) and the API Client Layer (#103). The backend (V1.30) remains
 * the only authority for authentication and authorization: this module
 * reflects identity/scopes the backend declared, guards routes for UX,
 * and reacts to 401/403 — it never duplicates authorization policies
 * and never decides access on its own.
 *
 * Credential rules (hard):
 * - No secret is embedded in the frontend or its configuration.
 * - Nothing is persisted in web storage or cookies from JavaScript.
 * - "session" mode (default): the server owns an httpOnly session
 *   cookie; this layer only asks an injected provider to restore /
 *   log in / log out and holds the declared identity in memory.
 * - "api-key" mode (transitional, while the backend only offers API
 *   keys): the key typed by the user lives in a closure variable in
 *   memory only, is injected per request as X-API-Key, and is cleared
 *   on logout, 401 and expiration. It never enters state snapshots,
 *   errors, hooks or logs.
 * - "oidc" mode (SaaS): login is a provider redirect (OIDC + PKCE);
 *   tokens stay with the provider/backend, never in this layer.
 */
"use strict";

(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.LlmAuth = api;
  }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY_PATTERN =
    /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var AUTH_MODES = ["session", "api-key", "oidc"];
  var AUTH_STATUSES = [
    "unknown", "initializing", "unauthenticated", "authenticating",
    "authenticated", "expired", "logging-out", "error",
  ];
  /* Route -> scope the backend requires. This mirrors the public
     contract for UX visibility/guards only; the backend re-checks
     every request and its 401/403 always wins. */
  var ROUTE_SCOPES = Object.freeze({
    "query": "execute",
    "execution": "read",
    "cognitive": "read",
    "history": "read",
    "system-status": "public",
    "login": "public",
    "unauthorized": "public",
    "forbidden": "public",
  });
  var KNOWN_SCOPES = ["read", "execute", "admin"];

  function AuthError(code, message) {
    this.name = "AuthError";
    this.code = code;
    this.message = message;
  }
  AuthError.prototype = Object.create(Error.prototype);
  AuthError.prototype.constructor = AuthError;

  function validateConfig(raw) {
    raw = raw || {};
    if (typeof raw !== "object" || Array.isArray(raw)) {
      throw new AuthError("INVALID_CONFIG", "configuração de autenticação inválida");
    }
    Object.keys(raw).forEach(function (key) {
      if (SECRET_KEY_PATTERN.test(key)) {
        throw new AuthError("SECRET_IN_FRONTEND_CONFIG",
          "configuração do frontend não pode conter segredos");
      }
    });
    var mode = AUTH_MODES.indexOf(raw.mode) >= 0 ? raw.mode : "session";
    return Object.freeze({ mode: mode });
  }

  function cleanString(value, max) {
    if (typeof value !== "string") { return null; }
    var trimmed = value.trim();
    if (!trimmed || trimmed.length > (max || 200)) { return null; }
    return trimmed;
  }

  function cleanScopes(raw) {
    if (!Array.isArray(raw)) { return []; }
    var scopes = [];
    raw.forEach(function (scope) {
      if (KNOWN_SCOPES.indexOf(scope) >= 0 &&
          scopes.indexOf(scope) < 0) {
        scopes.push(scope);
      }
    });
    return scopes;
  }

  /* Identity model: allowlisted fields only. Anything secret-like the
     backend/provider might send is dropped, never stored or rendered. */
  function normalizeIdentity(raw) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      return null;
    }
    var identity = {
      id: cleanString(raw.id || raw.subject || raw.user_id, 200),
      displayName: cleanString(
        raw.displayName || raw.display_name || raw.name, 120),
      email: cleanString(raw.email, 254),
      roles: Array.isArray(raw.roles)
        ? raw.roles.map(function (r) { return cleanString(r, 60); })
            .filter(Boolean).slice(0, 20)
        : [],
    };
    if (!identity.id && !identity.displayName && !identity.email) {
      return null;
    }
    return Object.freeze(identity);
  }

  /* Session model: what the backend declared, nothing invented.
     expiresAt is epoch milliseconds or null when not declared. */
  function normalizeSession(raw) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      return null;
    }
    if (raw.authenticated === false) { return null; }
    var expiresAt = null;
    if (typeof raw.expiresAt === "number" && isFinite(raw.expiresAt)) {
      expiresAt = raw.expiresAt;
    } else if (typeof raw.expires_at === "string") {
      var parsed = Date.parse(raw.expires_at);
      expiresAt = isNaN(parsed) ? null : parsed;
    }
    return Object.freeze({
      identity: normalizeIdentity(raw.identity || raw.user || raw),
      scopes: Object.freeze(cleanScopes(raw.scopes || raw.permissions)),
      expiresAt: expiresAt,
    });
  }

  function createAuthManager(options) {
    options = options || {};
    var config = validateConfig(options.config || {});
    var provider = options.provider || null;
    var now = typeof options.now === "function"
      ? options.now : function () { return Date.now(); };
    var listeners = [];
    if (typeof options.onChange === "function") {
      listeners.push(options.onChange);
    }

    /* Closure-only credential (api-key mode). Never in state. */
    var memoryCredential = null;

    var state = {
      status: "unknown",
      identity: null,
      scopes: [],
      expiresAt: null,
      error: null,
      returnRoute: null,
      correlationId: null,
      executionId: null,
    };

    function snapshot() {
      return Object.freeze({
        status: state.status,
        authenticated: state.status === "authenticated",
        identity: state.identity,
        scopes: state.scopes.slice(),
        expiresAt: state.expiresAt,
        error: state.error,
        returnRoute: state.returnRoute,
        correlationId: state.correlationId,
        executionId: state.executionId,
        mode: config.mode,
      });
    }

    function emit() {
      var snap = snapshot();
      listeners.slice().forEach(function (listener) {
        try { listener(snap); } catch (ignored) { /* listener fault */ }
      });
      return snap;
    }

    function clearSession(status, error) {
      memoryCredential = null;
      state.status = status;
      state.identity = null;
      state.scopes = [];
      state.expiresAt = null;
      state.error = error || null;
    }

    function applySession(session) {
      if (!session) {
        clearSession("unauthenticated", null);
        return emit();
      }
      if (session.expiresAt !== null && session.expiresAt <= now()) {
        clearSession("expired",
          "Sua sessão expirou. Entre novamente.");
        return emit();
      }
      state.status = "authenticated";
      state.identity = session.identity;
      state.scopes = session.scopes.slice();
      state.expiresAt = session.expiresAt;
      state.error = null;
      return emit();
    }

    function isExpired() {
      return state.expiresAt !== null && state.expiresAt <= now();
    }

    function checkExpiration() {
      if (state.status === "authenticated" && isExpired()) {
        clearSession("expired", "Sua sessão expirou. Entre novamente.");
        emit();
        return true;
      }
      return false;
    }

    /* Session initialization/restoration: ask the provider (server
       session or OIDC) who we are. No provider or no session is an
       honest unauthenticated state, never an invented identity. */
    function restore() {
      state.status = "initializing";
      state.error = null;
      emit();
      if (!provider || typeof provider.restore !== "function") {
        clearSession("unauthenticated", null);
        return Promise.resolve(emit());
      }
      return Promise.resolve()
        .then(function () { return provider.restore(); })
        .then(function (raw) { return applySession(normalizeSession(raw)); })
        .catch(function () {
          clearSession("unauthenticated",
            "Não foi possível verificar a sessão. Entre novamente.");
          return emit();
        });
    }

    function login(input) {
      input = input || {};
      state.status = "authenticating";
      state.error = null;
      emit();
      var attempt;
      if (config.mode === "api-key") {
        var key = typeof input.apiKey === "string" ? input.apiKey.trim() : "";
        if (!key) {
          clearSession("unauthenticated", "Informe a chave de acesso.");
          return Promise.resolve(emit());
        }
        /* Validate against the backend through the provider when one
           is injected; without a provider the key is only held in
           memory and the first API call (401) decides. Scopes are
           whatever the backend declares — never assumed here. */
        attempt = provider && typeof provider.login === "function"
          ? Promise.resolve().then(function () {
              return provider.login({ apiKey: key });
            })
          : Promise.resolve({ authenticated: true, scopes: [] });
        return attempt.then(function (raw) {
          var session = normalizeSession(raw);
          if (!session) {
            clearSession("unauthenticated",
              "Credenciais não aceitas. Verifique e tente novamente.");
            return emit();
          }
          memoryCredential = key;
          return applySession(session);
        }).catch(function () {
          clearSession("unauthenticated",
            "Credenciais não aceitas. Verifique e tente novamente.");
          return emit();
        });
      }
      if (!provider || typeof provider.login !== "function") {
        clearSession("unauthenticated",
          "Login não está disponível neste ambiente.");
        return Promise.resolve(emit());
      }
      /* session/oidc: credentials go straight to the provider/backend
         (or a redirect); this layer keeps none of them. */
      return Promise.resolve()
        .then(function () { return provider.login(input); })
        .then(function (raw) {
          var session = normalizeSession(raw);
          if (!session) {
            clearSession("unauthenticated",
              "Credenciais não aceitas. Verifique e tente novamente.");
            return emit();
          }
          return applySession(session);
        })
        .catch(function () {
          clearSession("unauthenticated",
            "Não foi possível entrar. Tente novamente.");
          return emit();
        });
    }

    function logout() {
      state.status = "logging-out";
      emit();
      var done = function () {
        clearSession("unauthenticated", null);
        state.returnRoute = null;
        return emit();
      };
      if (!provider || typeof provider.logout !== "function") {
        return Promise.resolve(done());
      }
      /* Local state is cleared even if the provider call fails. */
      return Promise.resolve()
        .then(function () { return provider.logout(); })
        .then(done, done);
    }

    function hasScope(scope) {
      checkExpiration();
      if (scope === "public") { return true; }
      if (state.status !== "authenticated") { return false; }
      if (state.scopes.indexOf("admin") >= 0) { return true; }
      if (scope === "read") {
        return state.scopes.indexOf("read") >= 0 ||
          state.scopes.indexOf("execute") >= 0;
      }
      return state.scopes.indexOf(scope) >= 0;
    }

    /* Route guard (UX only; backend re-checks). Distinct outcomes:
       unauthenticated/expired -> login, authenticated without the
       scope -> forbidden. Return route is an internal route name
       only, so no open-redirect is possible. */
    function guardRoute(routeName) {
      checkExpiration();
      var scope = Object.prototype.hasOwnProperty.call(
        ROUTE_SCOPES, routeName) ? ROUTE_SCOPES[routeName] : "read";
      if (scope === "public") {
        return Object.freeze({ allowed: true, redirect: null,
                               reason: "public" });
      }
      if (state.status !== "authenticated") {
        state.returnRoute = routeName;
        return Object.freeze({
          allowed: false, redirect: "login",
          reason: state.status === "expired" ? "expired"
                                             : "unauthenticated",
        });
      }
      if (!hasScope(scope)) {
        return Object.freeze({ allowed: false, redirect: "forbidden",
                               reason: "forbidden" });
      }
      return Object.freeze({ allowed: true, redirect: null,
                             reason: "authorized" });
    }

    function visibleRoutes() {
      checkExpiration();
      return Object.keys(ROUTE_SCOPES).filter(function (route) {
        return hasScope(ROUTE_SCOPES[route]);
      });
    }

    function consumeReturnRoute(fallback) {
      var route = state.returnRoute;
      state.returnRoute = null;
      if (route && Object.prototype.hasOwnProperty.call(
          ROUTE_SCOPES, route) && guardRoute(route).allowed) {
        return route;
      }
      return fallback || "query";
    }

    /* 401 != 403. 401 invalidates the session (clear everything,
       go to login). 403 keeps the session and shows forbidden. */
    function handleApiError(error) {
      if (!error) { return null; }
      if (error.correlationId) {
        state.correlationId = cleanString(error.correlationId, 200);
      }
      if (error.executionId) {
        state.executionId = cleanString(error.executionId, 200);
      }
      var status = error.status;
      var kind = error.kind;
      if (status === 401 || kind === "authentication") {
        var wasAuthenticated = state.status === "authenticated";
        clearSession(wasAuthenticated ? "expired" : "unauthenticated",
          "Sua sessão não está autenticada. Entre novamente.");
        emit();
        return Object.freeze({ action: "login", reason: "unauthorized" });
      }
      if (status === 403 || kind === "authorization") {
        emit();
        return Object.freeze({ action: "forbidden",
                               reason: "forbidden" });
      }
      return null;
    }

    /* API Client (#103) provider interface. */
    function getAuthState() {
      checkExpiration();
      return {
        authenticated: state.status === "authenticated",
        scopes: state.scopes.slice(),
      };
    }

    function getAuthHeaders() {
      checkExpiration();
      if (config.mode === "api-key" && memoryCredential &&
          state.status === "authenticated") {
        return { "X-API-Key": memoryCredential };
      }
      return {};
    }

    function setContext(context) {
      context = context || {};
      if (context.correlationId !== undefined) {
        state.correlationId = cleanString(context.correlationId, 200);
      }
      if (context.executionId !== undefined) {
        state.executionId = cleanString(context.executionId, 200);
      }
      return snapshot();
    }

    return Object.freeze({
      getState: snapshot,
      subscribe: function (listener) {
        listeners.push(listener);
        return function () {
          listeners = listeners.filter(function (l) {
            return l !== listener;
          });
        };
      },
      restore: restore,
      login: login,
      logout: logout,
      hasScope: hasScope,
      guardRoute: guardRoute,
      visibleRoutes: visibleRoutes,
      consumeReturnRoute: consumeReturnRoute,
      handleApiError: handleApiError,
      checkExpiration: checkExpiration,
      setContext: setContext,
      /* API client provider surface */
      getAuthState: getAuthState,
      getAuthHeaders: getAuthHeaders,
      onAuthenticationError: function (error) {
        handleApiError(error || { status: 401 });
      },
      onAuthorizationError: function (error) {
        handleApiError(error || { status: 403 });
      },
    });
  }

  return Object.freeze({
    AuthError: AuthError,
    AUTH_MODES: AUTH_MODES,
    AUTH_STATUSES: AUTH_STATUSES,
    ROUTE_SCOPES: ROUTE_SCOPES,
    validateConfig: validateConfig,
    normalizeIdentity: normalizeIdentity,
    normalizeSession: normalizeSession,
    createAuthManager: createAuthManager,
  });
});
