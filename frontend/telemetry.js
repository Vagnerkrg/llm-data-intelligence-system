/* UI Performance & Telemetry — issue #115.
 * Vanilla, dependency-free measurement layer over the shell (#102),
 * API Client (#103), UI Error & Loading States (#111) and System
 * Status (#114). Works offline on-premise and as a static SaaS
 * frontend; the transport is injected by the deployment and no
 * telemetry endpoint is invented here.
 *
 * Privacy by construction: events are built from an allowlist only.
 * Query text, prompts, responses, secrets, credentials, tokens,
 * headers, URLs and free-form metadata never enter an event — unknown
 * fields are dropped, paths are normalized to templates, and only
 * opaque correlation_id / execution_id values may correlate events.
 * Telemetry is disabled unless explicitly enabled in configuration,
 * metrics come only from real measurements (rates are null without
 * samples, never invented), and every entry point is failure-isolated:
 * a telemetry failure can never break the application.
 */
"use strict";
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) { root.LlmTelemetry = api; }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY = /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var SECRET_VALUE = /(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|bearer\s+\S{12,})/i;
  var ENVIRONMENTS = ["development", "testing", "staging", "production"];
  var ROUTES = ["query", "execution", "trace", "memory", "knowledge",
    "learning", "evolution", "history", "system-status", "login",
    "unauthorized", "forbidden", "not-found"];
  var EVENT_TYPES = ["app_startup", "page_load", "route_transition",
    "api_request", "query_submission", "view_loading", "ui_error",
    "retry", "resource", "web_vital"];
  var ERROR_KINDS = ["validation", "authentication", "authorization",
    "not_found", "rate_limit", "server", "network", "timeout",
    "cancelled", "contract", "unavailable", "unknown"];
  var METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"];
  var NAME_PATTERN = /^[a-z0-9][a-z0-9_.-]{0,63}$/;
  var ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;

  function isPlainObject(value) {
    return Boolean(value) && typeof value === "object" &&
      !Array.isArray(value);
  }

  function boundedInt(value, fallback, min, max) {
    return Number.isInteger(value) && value >= min && value <= max
      ? value : fallback;
  }

  /* Explicit configuration; disabled by default. Production sampling
   * defaults to 10% when enabled without an explicit rate, so turning
   * telemetry on in production never silently means "collect all". */
  function validateConfig(raw) {
    raw = isPlainObject(raw) ? raw : {};
    Object.keys(raw).forEach(function (key) {
      if (SECRET_KEY.test(key)) {
        throw new Error("telemetry config must not contain secrets");
      }
    });
    var environment = ENVIRONMENTS.indexOf(raw.environment) >= 0
      ? raw.environment : "development";
    var sampleRate = typeof raw.sampleRate === "number" &&
      Number.isFinite(raw.sampleRate) &&
      raw.sampleRate >= 0 && raw.sampleRate <= 1
      ? raw.sampleRate
      : (environment === "production" ? 0.1 : 1);
    var thresholds = isPlainObject(raw.thresholds) ? raw.thresholds : {};
    return Object.freeze({
      enabled: raw.enabled === true,
      environment: environment,
      sampleRate: sampleRate,
      batchSize: boundedInt(raw.batchSize, 20, 1, 100),
      maxQueue: boundedInt(raw.maxQueue, 200, 10, 1000),
      thresholds: Object.freeze({
        slowRequestMs: boundedInt(thresholds.slowRequestMs, 2000, 100, 60000),
        slowPageMs: boundedInt(thresholds.slowPageMs, 3000, 100, 60000),
        startupMs: boundedInt(thresholds.startupMs, 3000, 100, 60000),
      }),
    });
  }

  function safeId(value) {
    return typeof value === "string" && ID_PATTERN.test(value) &&
      !SECRET_VALUE.test(value) ? value : null;
  }

  /* "/executions/<uuid>/trace?x=1" -> "/executions/{id}/trace".
   * Hosts, query strings and identifier-looking segments never survive. */
  function normalizePath(path) {
    if (typeof path !== "string" || !path) { return null; }
    var clean = path.split(/[?#]/)[0];
    clean = clean.replace(/^[a-z][a-z0-9+.-]*:\/\/[^/]+/i, "");
    if (clean.charAt(0) !== "/") { clean = "/" + clean; }
    var rawSegments = clean.split("/").filter(Boolean);
    var segments = rawSegments.map(function (seg, index) {
      /* The segment after /executions/ is an execution identifier by
       * contract, whatever its format. */
      if (index > 0 && rawSegments[index - 1] === "executions") {
        return "{id}";
      }
      var decoded = seg;
      try { decoded = decodeURIComponent(seg); } catch (e) { /* keep */ }
      if (/^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(decoded) ||
          /^[0-9a-f]{16,}$/i.test(decoded) ||
          /^\d+$/.test(decoded) || decoded.length > 32 ||
          decoded.indexOf("@") >= 0 || SECRET_VALUE.test(decoded)) {
        return "{id}";
      }
      return /^[a-z0-9][a-z0-9._-]*$/i.test(decoded)
        ? decoded.toLowerCase() : "{id}";
    });
    var normalized = "/" + segments.join("/");
    return normalized.length <= 128 ? normalized : null;
  }

  function operationFor(method, path) {
    var normalized = normalizePath(path);
    if (!normalized) { return "api"; }
    if (normalized === "/ask") { return "query_submission"; }
    if (normalized === "/health") { return "system_status"; }
    if (normalized === "/executions") { return "history"; }
    var match = normalized.match(
      /^\/executions\/\{id\}(?:\/(trace|cognitive-state|memory|knowledge|learning|evolution))?$/);
    if (match) {
      return match[1] ? match[1].replace("-", "_") : "execution";
    }
    return "api";
  }

  function finiteNonNegative(value) {
    return typeof value === "number" && Number.isFinite(value) &&
      value >= 0 ? Math.round(value * 1000) / 1000 : null;
  }

  /* Allowlist construction: anything not copied here (query, prompt,
   * response, headers, metadata, ...) cannot reach the transport. */
  function sanitizeEvent(input, config, timestamp) {
    if (!isPlainObject(input) ||
        EVENT_TYPES.indexOf(input.type) < 0) { return null; }
    var event = {
      type: input.type,
      environment: config.environment,
      timestamp: timestamp,
    };
    if (typeof input.name === "string" && NAME_PATTERN.test(input.name)) {
      event.name = input.name;
    }
    var duration = finiteNonNegative(input.durationMs);
    if (duration !== null) { event.durationMs = duration; }
    var value = finiteNonNegative(input.value);
    if (value !== null) { event.value = value; }
    if (ROUTES.indexOf(input.route) >= 0) { event.route = input.route; }
    if (ROUTES.indexOf(input.fromRoute) >= 0) {
      event.fromRoute = input.fromRoute;
    }
    if (METHODS.indexOf(input.method) >= 0) {
      event.method = input.method;
    }
    var path = normalizePath(input.path);
    if (path) { event.path = path; }
    if (typeof input.operation === "string" &&
        NAME_PATTERN.test(input.operation)) {
      event.operation = input.operation;
    }
    if (Number.isInteger(input.status) &&
        input.status >= 100 && input.status <= 599) {
      event.status = input.status;
    }
    if (ERROR_KINDS.indexOf(input.errorKind) >= 0) {
      event.errorKind = input.errorKind;
    }
    var correlationId = safeId(input.correlationId);
    if (correlationId) { event.correlationId = correlationId; }
    var executionId = safeId(input.executionId);
    if (executionId) { event.executionId = executionId; }
    if (typeof input.slow === "boolean") { event.slow = input.slow; }
    if (Number.isInteger(input.count) && input.count >= 0) {
      event.count = input.count;
    }
    return event;
  }

  function createTelemetry(options) {
    options = isPlainObject(options) ? options : {};
    var config = validateConfig(options.config);
    var transport = typeof options.transport === "function"
      ? options.transport : null;
    var now = typeof options.now === "function" ? options.now
      : function () { return Date.now(); };
    var random = typeof options.random === "function" ? options.random
      : Math.random;
    var queue = [];
    var pendingRequests = {};
    var counters = {
      recorded: 0, sampledOut: 0, droppedQueueFull: 0,
      flushedEvents: 0, flushFailures: 0, requests: 0, errors: 0,
      timeouts: 0, cancelled: 0, retries: 0, slowRequests: 0,
      slowPages: 0,
    };

    function safeNow() {
      try {
        var value = now();
        return Number.isFinite(value) ? value : Date.now();
      } catch (error) { return Date.now(); }
    }

    function flush() {
      try {
        if (!config.enabled || !transport || queue.length === 0) {
          return Promise.resolve(false);
        }
        var batch = queue.splice(0, config.batchSize);
        return Promise.resolve()
          .then(function () { return transport(batch); })
          .then(function () {
            counters.flushedEvents += batch.length;
            return true;
          })
          .catch(function () {
            /* Failure isolation: drop the batch, count it, move on.
             * Telemetry must never retry-storm or break the UI. */
            counters.flushFailures += 1;
            return false;
          });
      } catch (error) {
        counters.flushFailures += 1;
        return Promise.resolve(false);
      }
    }

    function record(input) {
      try {
        if (!config.enabled) { return false; }
        var sampled;
        try { sampled = random() < config.sampleRate; }
        catch (error) { sampled = false; }
        if (!sampled) { counters.sampledOut += 1; return false; }
        var event = sanitizeEvent(input, config, safeNow());
        if (!event) { return false; }
        if (queue.length >= config.maxQueue) {
          counters.droppedQueueFull += 1;
          return false;
        }
        queue.push(event);
        counters.recorded += 1;
        if (queue.length >= config.batchSize) { flush(); }
        return true;
      } catch (error) {
        return false;
      }
    }

    function recordDuration(type, name, durationMs, extra) {
      var input = Object.assign({}, extra || {},
        { type: type, name: name, durationMs: durationMs });
      if ((type === "page_load" || type === "route_transition") &&
          typeof durationMs === "number" &&
          durationMs > config.thresholds.slowPageMs) {
        input.slow = true;
        counters.slowPages += 1;
      }
      if (type === "app_startup" && typeof durationMs === "number" &&
          durationMs > config.thresholds.startupMs) {
        input.slow = true;
      }
      return record(input);
    }

    function startTimer() {
      var started = safeNow();
      return function end(type, name, extra) {
        return recordDuration(type, name, safeNow() - started, extra);
      };
    }

    /* API Client (#103) hooks: duration + outcome per request, mapped
     * to the view/query operation. Error payloads contribute only
     * kind/status — never message or detail. */
    function apiHooks() {
      return {
        onRequestStart: function (event) {
          try {
            if (!event || !event.correlationId) { return; }
            pendingRequests[event.correlationId] = {
              started: safeNow(), method: event.method,
              path: event.path, executionId: event.executionId,
            };
          } catch (error) { /* isolated */ }
        },
        onRequestEnd: function (event) {
          try {
            if (!event) { return; }
            var pending = pendingRequests[event.correlationId];
            delete pendingRequests[event.correlationId];
            var durationMs = pending
              ? safeNow() - pending.started : null;
            var operation = operationFor(event.method, event.path);
            var error = isPlainObject(event.error) ? event.error : null;
            var errorKind = error &&
              ERROR_KINDS.indexOf(error.kind) >= 0 ? error.kind : null;
            counters.requests += 1;
            if (error) {
              counters.errors += 1;
              if (errorKind === "timeout") { counters.timeouts += 1; }
              if (errorKind === "cancelled") {
                counters.cancelled += 1;
              }
            }
            var slow = typeof durationMs === "number" &&
              durationMs > config.thresholds.slowRequestMs;
            if (slow) { counters.slowRequests += 1; }
            var base = {
              method: event.method, path: event.path,
              operation: operation, durationMs: durationMs,
              status: error ? error.status : null,
              errorKind: errorKind,
              correlationId: event.correlationId,
              executionId: event.executionId ||
                (pending && pending.executionId),
              slow: slow,
            };
            record(Object.assign({ type: "api_request" }, base));
            if (operation === "query_submission") {
              record(Object.assign(
                { type: "query_submission" }, base));
            } else if (operation !== "api" &&
                operation !== "system_status") {
              record(Object.assign(
                { type: "view_loading", name: operation }, base));
            }
          } catch (error) { /* isolated */ }
        },
      };
    }

    function recordRetry(extra) {
      counters.retries += 1;
      return record(Object.assign({ type: "retry" }, extra || {}));
    }

    function recordUiError(category, extra) {
      return record(Object.assign({}, extra || {}, {
        type: "ui_error",
        errorKind: ERROR_KINDS.indexOf(category) >= 0
          ? category : "unknown",
      }));
    }

    function performanceApi(injected) {
      if (injected) { return injected; }
      return typeof performance !== "undefined" ? performance : null;
    }

    /* Startup/page timing from the Navigation Timing entry when the
     * browser provides it; nothing is estimated when it does not. */
    function measureStartup(injected) {
      try {
        var perf = performanceApi(injected);
        if (!perf) { return false; }
        var entries = typeof perf.getEntriesByType === "function"
          ? perf.getEntriesByType("navigation") : [];
        var nav = entries && entries[0];
        if (nav && Number.isFinite(nav.duration) && nav.duration > 0) {
          return recordDuration("app_startup", "navigation",
            nav.duration);
        }
        if (typeof perf.now === "function") {
          return recordDuration("app_startup", "performance_now",
            perf.now());
        }
        return false;
      } catch (error) { return false; }
    }

    /* Aggregate resource timing only: counts and durations, never
     * resource names or URLs. */
    function collectResources(injected) {
      try {
        var perf = performanceApi(injected);
        if (!perf || typeof perf.getEntriesByType !== "function") {
          return false;
        }
        var entries = perf.getEntriesByType("resource") || [];
        if (!entries.length) { return false; }
        var total = 0;
        var slowest = 0;
        entries.forEach(function (entry) {
          var duration = finiteNonNegative(entry && entry.duration);
          if (duration !== null) {
            total += duration;
            slowest = Math.max(slowest, duration);
          }
        });
        return record({
          type: "resource", name: "aggregate",
          count: entries.length, durationMs: total, value: slowest,
        });
      } catch (error) { return false; }
    }

    /* Core Web Vitals where the platform exposes them: FCP from paint
     * timing, DCL/load from navigation timing, LCP/CLS via an
     * injected PerformanceObserver. Values only, no content. */
    function collectWebVitals(injected) {
      try {
        var perf = performanceApi(injected);
        if (!perf || typeof perf.getEntriesByType !== "function") {
          return false;
        }
        var recorded = false;
        (perf.getEntriesByType("paint") || []).forEach(function (e) {
          if (e && e.name === "first-contentful-paint" &&
              Number.isFinite(e.startTime)) {
            recorded = record({ type: "web_vital", name: "fcp",
              value: e.startTime }) || recorded;
          }
        });
        var nav = (perf.getEntriesByType("navigation") || [])[0];
        if (nav) {
          if (Number.isFinite(nav.domContentLoadedEventEnd) &&
              nav.domContentLoadedEventEnd > 0) {
            recorded = record({ type: "web_vital", name: "dcl",
              value: nav.domContentLoadedEventEnd }) || recorded;
          }
          if (Number.isFinite(nav.loadEventEnd) &&
              nav.loadEventEnd > 0) {
            recorded = record({ type: "web_vital", name: "load",
              value: nav.loadEventEnd }) || recorded;
          }
        }
        return recorded;
      } catch (error) { return false; }
    }

    function observeWebVitals(ObserverCtor) {
      try {
        var Ctor = ObserverCtor ||
          (typeof PerformanceObserver !== "undefined"
            ? PerformanceObserver : null);
        if (!Ctor) { return null; }
        var observer = new Ctor(function (list) {
          try {
            list.getEntries().forEach(function (entry) {
              if (entry.entryType === "largest-contentful-paint") {
                record({ type: "web_vital", name: "lcp",
                  value: entry.startTime });
              } else if (entry.entryType === "layout-shift" &&
                  !entry.hadRecentInput) {
                record({ type: "web_vital", name: "cls",
                  value: entry.value });
              }
            });
          } catch (error) { /* isolated */ }
        });
        observer.observe({ type: "largest-contentful-paint",
          buffered: true });
        observer.observe({ type: "layout-shift", buffered: true });
        return observer;
      } catch (error) { return null; }
    }

    function rate(numerator) {
      return counters.requests > 0
        ? numerator / counters.requests : null;
    }

    /* Diagnostics for System Status (#114): counters and rates from
     * real samples only; rates are null until requests exist. */
    function diagnostics() {
      return {
        enabled: config.enabled,
        environment: config.environment,
        sampleRate: config.sampleRate,
        transportConfigured: Boolean(transport),
        queueLength: queue.length,
        thresholds: config.thresholds,
        counters: Object.assign({}, counters),
        rates: {
          errorRate: rate(counters.errors),
          retryRate: rate(counters.retries),
          timeoutRate: rate(counters.timeouts),
          cancelledRate: rate(counters.cancelled),
        },
      };
    }

    return Object.freeze({
      config: config,
      record: record,
      recordDuration: recordDuration,
      startTimer: startTimer,
      apiHooks: apiHooks,
      recordRetry: recordRetry,
      recordUiError: recordUiError,
      measureStartup: measureStartup,
      collectResources: collectResources,
      collectWebVitals: collectWebVitals,
      observeWebVitals: observeWebVitals,
      diagnostics: diagnostics,
      flush: flush,
      peekQueue: function () { return queue.slice(); },
      setEnabled: function (enabled) {
        config = validateConfig(Object.assign({}, config, {
          enabled: enabled === true,
          thresholds: config.thresholds,
        }));
        if (!config.enabled) { queue = []; pendingRequests = {}; }
        return config.enabled;
      },
    });
  }

  return Object.freeze({
    EVENT_TYPES: EVENT_TYPES,
    ROUTES: ROUTES,
    ERROR_KINDS: ERROR_KINDS,
    validateConfig: validateConfig,
    sanitizeEvent: sanitizeEvent,
    normalizePath: normalizePath,
    operationFor: operationFor,
    createTelemetry: createTelemetry,
  });
});
