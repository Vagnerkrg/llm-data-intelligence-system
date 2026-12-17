/* Execution History — issue #110.
 * Vanilla state layer over shell #102, API Client #103, auth #104 and
 * Execution Dashboard #106. Consumes only getExecutions(); backend is
 * source of truth for pagination, sorting and filtering, so returned
 * order is never rearranged and no execution data is reconstructed or
 * stored independently. Honest contract gap: the current API contract
 * publishes no list endpoint, so getExecutions() rejects with
 * EXECUTIONS_LIST_UNSUPPORTED and this view shows "unavailable"
 * instead of fabricating history. Query/date filters are sent only
 * when the deployment declares backend support in configuration.
 */
"use strict";
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) { root.LlmHistory = api; }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY = /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var SECRET_VALUE = /(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|bearer\s+\S{12,})/gi;
  var STATUSES = Object.freeze(["created", "queued", "running",
    "succeeded", "completed", "failed", "cancelled", "canceled"]);
  var STATUS_LABELS = Object.freeze({
    created: "Criada", queued: "Na fila", running: "Em execução",
    succeeded: "Concluída", completed: "Concluída", failed: "Falhou",
    cancelled: "Cancelada", canceled: "Cancelada",
  });
  var SORTS = Object.freeze(["created_at", "finished_at", "duration_ms",
    "status"]);
  var VIEW_STATES = Object.freeze(["idle", "loading", "ready", "empty",
    "unavailable", "not_found", "error", "unknown"]);
  var ERRORS = Object.freeze({
    authentication: "Sua sessão não está autenticada ou expirou. Entre novamente.",
    authorization: "Você não tem permissão para ver o histórico de execuções.",
    not_found: "Histórico de execuções não encontrado.",
    rate_limit: "Muitas solicitações. Aguarde um instante e tente atualizar.",
    timeout: "O carregamento demorou demais. Tente atualizar manualmente.",
    unavailable: "O histórico está temporariamente indisponível. Tente novamente em alguns instantes.",
    unsupported: "O histórico de execuções ainda não é suportado pelo contrato da API.",
    network: "Não foi possível comunicar com o serviço. Verifique a conexão e tente novamente.",
    cancelled: "O carregamento foi interrompido.",
    contract: "A resposta do serviço veio em formato inesperado. Tente novamente; se persistir, avise o suporte.",
    server: "Ocorreu um erro interno ao carregar o histórico. Tente novamente; se persistir, avise o suporte.",
    unexpected: "Algo deu errado ao carregar o histórico. Tente novamente.",
  });

  function validateConfig(raw) {
    raw = raw || {};
    if (typeof raw !== "object" || Array.isArray(raw)) {
      throw new Error("configuração inválida");
    }
    Object.keys(raw).forEach(function (k) {
      if (SECRET_KEY.test(k)) {
        throw new Error("configuração do frontend não pode conter segredos");
      }
    });
    function bounded(v, min, max, d) {
      return Number.isInteger(v) && v >= min && v <= max ? v : d;
    }
    return Object.freeze({
      pageSize: bounded(raw.historyPageSize, 1, 50, 10),
      summaryMaxLength: bounded(raw.historySummaryMaxLength, 40, 2000, 280),
      supportsDateFilter: raw.historySupportsDateFilter === true,
      supportsQuerySearch: raw.historySupportsQuerySearch === true,
    });
  }
  function safeId(v) {
    if (typeof v !== "string") { return null; }
    var t = v.trim();
    return t && t.length <= 200 && !/[\s<>"']/.test(t) ? t : null;
  }
  function sanitizeContent(v, max) {
    if (typeof v !== "string") { return null; }
    var text = v.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, " ")
      .replace(SECRET_VALUE, "[conteúdo sensível omitido]")
      .replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
        "[e-mail omitido]").trim();
    if (!text) { return null; }
    var limit = max || 280;
    return { text: text.slice(0, limit), truncated: text.length > limit };
  }
  function safeText(v, max) {
    var s = sanitizeContent(v, max || 500);
    return s ? s.text : null;
  }
  function declaredText(obj, keys, max) {
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
      return null;
    }
    for (var i = 0; i < keys.length; i++) {
      if (!SECRET_KEY.test(keys[i])) {
        var t = sanitizeContent(obj[keys[i]], max);
        if (t) { return t; }
      }
    }
    return null;
  }
  function normalizeItem(raw, config) {
    var item = raw && typeof raw === "object" && !Array.isArray(raw)
      ? raw : {};
    var executionId = safeId(item.executionId) ||
      safeId(item.execution_id);
    if (!executionId) { return null; }
    var status = typeof item.status === "string"
      ? item.status.toLowerCase() : null;
    var metadata = item.metadata && typeof item.metadata === "object" &&
      !Array.isArray(item.metadata) ? item.metadata : {};
    var result = item.result && typeof item.result === "object" &&
      !Array.isArray(item.result) ? item.result : {};
    /* Summaries only when the backend declared them (metadata/result);
       never reconstructed from internal data. */
    var querySummary = declaredText(metadata,
      ["query_summary", "querySummary", "query", "question"],
      config.summaryMaxLength) ||
      declaredText(item, ["query_summary", "querySummary"],
        config.summaryMaxLength);
    var resultSummary = declaredText(metadata,
      ["result_summary", "resultSummary"], config.summaryMaxLength) ||
      declaredText(result, ["summary", "answer"],
        config.summaryMaxLength) ||
      declaredText(item, ["result_summary", "resultSummary"],
        config.summaryMaxLength);
    return Object.freeze({
      executionId: executionId,
      status: STATUSES.indexOf(status) >= 0 ? status : null,
      statusLabel: STATUSES.indexOf(status) >= 0
        ? STATUS_LABELS[status] : "Status desconhecido",
      createdAt: safeText(item.createdAt || item.created_at, 80),
      startedAt: safeText(item.startedAt || item.started_at, 80),
      finishedAt: safeText(item.finishedAt || item.finished_at, 80),
      durationMs: Number.isFinite(item.durationMs)
        ? item.durationMs
        : Number.isFinite(item.duration_ms) ? item.duration_ms : null,
      correlationId: safeId(item.correlationId) ||
        safeId(metadata.correlation_id),
      querySummary: querySummary ? querySummary.text : null,
      querySummaryTruncated: querySummary
        ? querySummary.truncated : false,
      resultSummary: resultSummary ? resultSummary.text : null,
      resultSummaryTruncated: resultSummary
        ? resultSummary.truncated : false,
      links: Object.freeze({
        execution: "#/execution/" + encodeURIComponent(executionId),
        trace: "#/trace/" + encodeURIComponent(executionId),
        memory: "#/memory/" + encodeURIComponent(executionId),
        knowledge: "#/knowledge/" + encodeURIComponent(executionId),
        learning: "#/learning/" + encodeURIComponent(executionId),
        evolution: "#/evolution/" + encodeURIComponent(executionId),
      }),
    });
  }
  function normalizeModel(raw, criteria, config) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      throw { kind: "contract", status: null };
    }
    var list = Array.isArray(raw.items) ? raw.items
      : Array.isArray(raw.executions) ? raw.executions : null;
    if (!list) { throw { kind: "contract", status: null }; }
    /* Backend order is preserved exactly; invalid items are dropped,
       never repaired with invented data. */
    var items = list.map(function (item) {
      return normalizeItem(item, config);
    }).filter(Boolean);
    var metadata = raw.metadata && typeof raw.metadata === "object" &&
      !Array.isArray(raw.metadata) ? raw.metadata : {};
    var total = Number.isInteger(raw.total) && raw.total >= 0
      ? raw.total : items.length;
    var declaredPages = Number.isInteger(metadata.total_pages) &&
      metadata.total_pages >= 0 ? metadata.total_pages
      : Number.isInteger(metadata.totalPages) &&
        metadata.totalPages >= 0 ? metadata.totalPages : null;
    var totalPages = declaredPages !== null ? declaredPages
      : Math.ceil(total / criteria.pageSize);
    return Object.freeze({
      items: items,
      total: total,
      page: criteria.page,
      pageSize: criteria.pageSize,
      totalPages: totalPages,
      hasPrevious: criteria.page > 1,
      hasNext: criteria.page < totalPages,
      dropped: list.length - items.length,
    });
  }
  function defaultCriteria(config) {
    return {
      page: 1, pageSize: config.pageSize, status: "",
      executionId: "", query: "", dateFrom: "", dateTo: "",
      sort: "created_at", order: "desc",
    };
  }
  function normalizeCriteria(raw, config) {
    var base = defaultCriteria(config);
    raw = raw && typeof raw === "object" ? raw : {};
    function bounded(v, min, max, d) {
      return Number.isInteger(v) && v >= min && v <= max ? v : d;
    }
    var status = typeof raw.status === "string"
      ? raw.status.toLowerCase() : "";
    var date = function (v) {
      return typeof v === "string" &&
        /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "";
    };
    return Object.freeze({
      page: bounded(raw.page, 1, 100000, base.page),
      pageSize: bounded(raw.pageSize, 1, 50, base.pageSize),
      status: STATUSES.indexOf(status) >= 0 ? status : "",
      executionId: safeText(raw.executionId, 200) || "",
      query: config.supportsQuerySearch
        ? safeText(raw.query, 200) || "" : "",
      dateFrom: config.supportsDateFilter ? date(raw.dateFrom) : "",
      dateTo: config.supportsDateFilter ? date(raw.dateTo) : "",
      sort: SORTS.indexOf(raw.sort) >= 0 ? raw.sort : base.sort,
      order: raw.order === "asc" ? "asc" : "desc",
    });
  }
  function buildQuery(criteria, config) {
    /* Only declared backend capabilities are sent: pagination, status,
       execution_id and sorting are core; query/date only when the
       deployment declares support. */
    var query = {
      page: criteria.page, page_size: criteria.pageSize,
      sort: criteria.sort, order: criteria.order,
    };
    if (criteria.status) { query.status = criteria.status; }
    if (criteria.executionId) {
      query.execution_id = criteria.executionId;
    }
    if (config.supportsQuerySearch && criteria.query) {
      query.query = criteria.query;
    }
    if (config.supportsDateFilter && criteria.dateFrom) {
      query.date_from = criteria.dateFrom;
    }
    if (config.supportsDateFilter && criteria.dateTo) {
      query.date_to = criteria.dateTo;
    }
    return query;
  }
  function mapError(error) {
    var status = error && Number.isInteger(error.status)
      ? error.status : null;
    var kind = error && typeof error.kind === "string" ? error.kind : null;
    var code = error && typeof error.code === "string" ? error.code : null;
    var key;
    if (code === "EXECUTIONS_LIST_UNSUPPORTED") { key = "unsupported"; }
    else if (kind === "cancelled") { key = "cancelled"; }
    else if (kind === "timeout" || status === 408 || status === 504) {
      key = "timeout";
    } else if (status === 401 || kind === "authentication") {
      key = "authentication";
    } else if (status === 403 || kind === "authorization") {
      key = "authorization";
    } else if (status === 404 || kind === "not_found") {
      key = "not_found";
    } else if (status === 429 || kind === "rate_limit") {
      key = "rate_limit";
    } else if (status === 502 || status === 503 ||
        kind === "infrastructure") {
      key = "unavailable";
    } else if (kind === "network") { key = "network"; }
    else if (kind === "contract") { key = "contract"; }
    else if (status !== null && status >= 500) { key = "server"; }
    else { key = "unexpected"; }
    return Object.freeze({
      key: key, status: status, message: ERRORS[key],
      correlationId: safeId(error && error.correlationId),
      retryable: ["timeout", "unavailable", "network", "server",
        "rate_limit"].indexOf(key) >= 0,
    });
  }
  function formatTimestamp(v, locale) {
    if (typeof v !== "string" || !v.trim()) { return null; }
    var d = new Date(v);
    if (Number.isNaN(d.getTime())) { return null; }
    try {
      return new Intl.DateTimeFormat(locale || "pt-BR",
        { dateStyle: "short", timeStyle: "medium" }).format(d);
    } catch (e) { return d.toISOString(); }
  }
  function formatDuration(durationMs) {
    if (!Number.isFinite(durationMs) || durationMs < 0) { return null; }
    if (durationMs < 1000) { return Math.round(durationMs) + " ms"; }
    return (durationMs / 1000).toFixed(2).replace(".", ",") + " s";
  }
  function createHistoryController(options) {
    options = options || {};
    var config = validateConfig(options.config || {});
    var apiClient = options.apiClient || null;
    var auth = options.auth || null;
    var onChange = typeof options.onChange === "function"
      ? options.onChange : function () {};
    var state = {
      viewState: "idle", model: null, error: null, busy: false,
      refreshing: false, criteria: normalizeCriteria({}, config),
      lastUpdatedAt: null,
    };
    var seq = 0, abort = null;
    function canRead() {
      return !auth || typeof auth.hasScope !== "function" ||
        auth.hasScope("read");
    }
    function snapshot() {
      return Object.freeze({
        viewState: state.viewState, model: state.model,
        items: state.model ? state.model.items : [],
        criteria: state.criteria, error: state.error,
        busy: state.busy, refreshing: state.refreshing,
        supportsDateFilter: config.supportsDateFilter,
        supportsQuerySearch: config.supportsQuerySearch,
        lastUpdatedAt: state.lastUpdatedAt,
      });
    }
    function emit() { onChange(snapshot()); }
    function fail(error) {
      var mapped = mapError(error);
      state.error = mapped; state.busy = false; state.refreshing = false;
      if (["authentication", "authorization", "not_found"]
          .indexOf(mapped.key) >= 0) {
        state.model = null;
      }
      state.viewState = mapped.key === "unsupported" ||
          mapped.key === "unavailable" || mapped.key === "rate_limit"
        ? "unavailable"
        : mapped.key === "not_found" ? "not_found" : "error";
      emit();
      return snapshot();
    }
    function load(criteria, refresh) {
      state.criteria = normalizeCriteria(
        Object.assign({}, state.criteria, criteria || {}), config);
      seq += 1;
      var mySeq = seq;
      if (abort && typeof abort.abort === "function") { abort.abort(); }
      abort = null;
      state.error = null;
      if (!canRead()) {
        return Promise.resolve(fail(
          { kind: "authorization", status: 403 }));
      }
      if (!apiClient || typeof apiClient.getExecutions !== "function") {
        state.model = null; state.viewState = "unavailable";
        state.error = mapError(
          { kind: "infrastructure", status: 503 });
        emit();
        return Promise.resolve(snapshot());
      }
      state.busy = true;
      state.refreshing = Boolean(refresh && state.model);
      if (!state.refreshing) { state.viewState = "loading"; }
      emit();
      var callOptions = {};
      if (typeof AbortController !== "undefined") {
        abort = new AbortController();
        callOptions.signal = abort.signal;
      }
      var query = buildQuery(state.criteria, config);
      return Promise.resolve().then(function () {
        return apiClient.getExecutions(query, callOptions);
      }).then(function (raw) {
        if (mySeq !== seq) { return snapshot(); }
        var model = normalizeModel(raw, state.criteria, config);
        state.model = model; state.busy = false;
        state.refreshing = false; state.error = null;
        state.viewState = model.items.length ? "ready" : "empty";
        state.lastUpdatedAt = new Date().toISOString();
        emit();
        return snapshot();
      }).catch(function (error) {
        if (mySeq !== seq) { return snapshot(); }
        return fail(error);
      });
    }
    return Object.freeze({
      getState: snapshot,
      load: function (criteria) { return load(criteria, false); },
      refresh: function () { return load({}, true); },
      applyFilters: function (filters) {
        return load(Object.assign({}, filters || {}, { page: 1 }), false);
      },
      setPage: function (page) { return load({ page: page }, false); },
      nextPage: function () {
        return state.model && state.model.hasNext
          ? load({ page: state.criteria.page + 1 }, false)
          : Promise.resolve(snapshot());
      },
      previousPage: function () {
        return state.model && state.model.hasPrevious
          ? load({ page: state.criteria.page - 1 }, false)
          : Promise.resolve(snapshot());
      },
      setPageSize: function (pageSize) {
        return load({ pageSize: pageSize, page: 1 }, false);
      },
      setSort: function (sort, order) {
        return load({ sort: sort, order: order, page: 1 }, false);
      },
      stop: function () {
        seq += 1;
        if (abort && typeof abort.abort === "function") { abort.abort(); }
        state.busy = false; state.refreshing = false;
      },
    });
  }
  return Object.freeze({
    STATUSES: STATUSES, STATUS_LABELS: STATUS_LABELS, SORTS: SORTS,
    VIEW_STATES: VIEW_STATES, validateConfig: validateConfig,
    sanitizeContent: sanitizeContent, normalizeItem: normalizeItem,
    normalizeModel: normalizeModel, normalizeCriteria: normalizeCriteria,
    buildQuery: buildQuery, mapError: mapError,
    formatTimestamp: formatTimestamp, formatDuration: formatDuration,
    createHistoryController: createHistoryController,
  });
});
