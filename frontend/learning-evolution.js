/* Learning & Evolution Views — issue #109.
 * Vanilla state layer over shell #102, API Client #103, auth #104,
 * Execution Dashboard #106, Cognitive Trace #107 and Memory &
 * Knowledge #108. Consumes only getLearning()/getEvolution(); the UI
 * never implements learning/evolution, executes adaptations, alters
 * knowledge/memory/policies or approves privileged operations.
 * Backend is source of truth: signals, decisions, risk, status,
 * before/after and history are shown only when declared by the API
 * contract (signals/outcomes, decisions/adaptations, provenance,
 * result or metadata). Nothing is inferred or fabricated.
 */
"use strict";
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) { root.LlmLearningEvolution = api; }
})(typeof window !== "undefined" ? window : null, function () {
  var SECRET_KEY = /(secret|password|passwd|token|api[_-]?key|credential|private|authorization|cookie)/i;
  var SECRET_VALUE = /(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|bearer\s+\S{12,})/gi;
  var KINDS = Object.freeze({
    learning: { label: "Aprendizado", method: "getLearning" },
    evolution: { label: "Evolução", method: "getEvolution" },
  });
  var CATEGORIES = Object.freeze({
    signal: "Sinais de aprendizado",
    outcome: "Resultados de aprendizado",
    knowledge_update: "Atualizações de conhecimento",
    decision: "Decisões de evolução",
    adaptation: "Adaptações",
    history: "Histórico de evolução",
  });
  var VIEW_STATES = Object.freeze(["idle", "loading", "ready", "empty",
    "unavailable", "not_found", "error", "unknown"]);
  var ERRORS = Object.freeze({
    authentication: "Sua sessão não está autenticada ou expirou. Entre novamente.",
    authorization: "Você não tem permissão para ver estes dados desta execução.",
    not_found: "Execução não encontrada.",
    timeout: "O carregamento demorou demais. Tente atualizar manualmente.",
    unavailable: "Estes dados estão temporariamente indisponíveis. Tente novamente em alguns instantes.",
    network: "Não foi possível comunicar com o serviço. Verifique a conexão e tente novamente.",
    cancelled: "O carregamento foi interrompido.",
    contract: "A resposta do serviço veio em formato inesperado. Tente novamente; se persistir, avise o suporte.",
    server: "Ocorreu um erro interno ao carregar estes dados. Tente novamente; se persistir, avise o suporte.",
    unexpected: "Algo deu errado ao carregar estes dados. Tente novamente.",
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
      maxEvents: bounded(raw.learningEvolutionMaxEvents, 1, 1000, 200),
      contentMaxLength: bounded(
        raw.learningEvolutionContentMaxLength, 200, 20000, 4000),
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
    var limit = max || 4000;
    return { text: text.slice(0, limit), truncated: text.length > limit };
  }
  function safeText(v, max) {
    var s = sanitizeContent(v, max || 500);
    return s ? s.text : null;
  }
  function metadataEntries(metadata, limit) {
    var entries = [], max = limit || 24;
    function visit(value, path, depth) {
      if (entries.length >= max || depth > 3) { return; }
      if (value === null || value === undefined) {
        if (path) { entries.push({ key: path, value: "não informado" }); }
        return;
      }
      if (typeof value === "string") {
        var t = safeText(value, 500);
        if (t && path) { entries.push({ key: path, value: t }); }
        return;
      }
      if ((typeof value === "number" && Number.isFinite(value)) ||
          typeof value === "boolean") {
        entries.push({ key: path, value: String(value) });
        return;
      }
      if (Array.isArray(value)) {
        if (!value.length) {
          entries.push({ key: path, value: "lista vazia" });
          return;
        }
        value.slice(0, 8).forEach(function (x, i) {
          visit(x, path + "[" + i + "]", depth + 1);
        });
        return;
      }
      if (typeof value === "object") {
        Object.keys(value).sort().forEach(function (k) {
          if (!SECRET_KEY.test(k)) {
            visit(value[k], path ? path + "." + k : k, depth + 1);
          }
        });
      }
    }
    if (metadata && typeof metadata === "object" &&
        !Array.isArray(metadata)) {
      visit(metadata, "", 0);
    }
    return entries.slice(0, max);
  }
  function firstText(obj, keys) {
    if (!obj || typeof obj !== "object") { return null; }
    for (var i = 0; i < keys.length; i++) {
      var t = safeText(obj[keys[i]], 500);
      if (t) { return t; }
    }
    return null;
  }
  function declaredText(item, keys) {
    /* Only fields the backend actually declared (item, provenance,
       result or metadata); never inferred. */
    return firstText(item, keys) ||
      firstText(item.provenance, keys) ||
      firstText(item.result, keys) ||
      firstText(item.metadata, keys);
  }
  function normalizeEvent(raw, index, category, config) {
    var item = raw && typeof raw === "object" && !Array.isArray(raw)
      ? raw : {};
    var metadata = item.metadata && typeof item.metadata === "object" &&
      !Array.isArray(item.metadata) ? item.metadata : {};
    var type = firstText(item, ["signalType", "outcomeType",
      "decisionType", "adaptationType", "type", "status"]) ||
      firstText(metadata, ["type", "status"]);
    var description = sanitizeContent(
      declaredText(item, ["description", "summary", "message", "reason",
        "result_summary", "adaptation_result"]),
      config.contentMaxLength);
    var before = declaredText(item, ["before", "before_summary",
      "previous_behavior"]);
    var after = declaredText(item, ["after", "after_summary",
      "new_behavior", "improved_behavior"]);
    return Object.freeze({
      key: safeId(item.id) || (category + "-" + (index + 1)),
      id: safeId(item.id),
      category: category,
      categoryLabel: CATEGORIES[category],
      sequence: index + 1,
      title: type || CATEGORIES[category].replace(/s$/, "") +
        " " + (index + 1),
      type: type,
      /* Declared-only attributes; null means not declared. */
      confidence: Number.isFinite(item.confidence)
        ? item.confidence : null,
      success: typeof item.success === "boolean" ? item.success : null,
      applied: typeof item.applied === "boolean" ? item.applied : null,
      trigger: safeText(item.trigger, 500),
      riskLevel: declaredText(item, ["risk_level", "riskLevel", "risk"]),
      status: declaredText(item, ["status", "adaptation_status",
        "state"]),
      evaluationRef: declaredText(item, ["evaluation_id",
        "evaluation_ref", "source_evaluation", "evaluation"]),
      beforeAfter: before || after
        ? { before: before, after: after } : null,
      description: description ? description.text : null,
      descriptionTruncated: description ? description.truncated : false,
      timestamp: firstText(item, ["timestamp", "created_at",
        "occurred_at"]) || firstText(metadata, ["timestamp",
        "created_at", "occurred_at"]),
      provenanceEntries: metadataEntries(item.provenance),
      resultEntries: metadataEntries(item.result),
      metadataEntries: metadataEntries(metadata),
    });
  }
  function declaredList(metadata, keys) {
    for (var i = 0; i < keys.length; i++) {
      if (Array.isArray(metadata[keys[i]])) { return metadata[keys[i]]; }
    }
    return [];
  }
  function contractError(id) {
    return { kind: "contract", status: null, executionId: id || null };
  }
  function normalizeModel(raw, requestedId, kind, config) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      throw contractError(requestedId);
    }
    var executionId = safeId(raw.executionId);
    if (!executionId || executionId !== requestedId) {
      throw contractError(requestedId);
    }
    var metadata = raw.metadata && typeof raw.metadata === "object" &&
      !Array.isArray(raw.metadata) ? raw.metadata : {};
    var groups = kind === "learning"
      ? [["signal", raw.signals], ["outcome", raw.outcomes],
         ["knowledge_update", declaredList(metadata,
           ["knowledge_updates", "knowledgeUpdates"])]]
      : [["decision", raw.decisions], ["adaptation", raw.adaptations],
         ["history", declaredList(metadata,
           ["history", "evolution_history", "evolutionHistory"])]];
    var events = [];
    groups.forEach(function (pair) {
      var list = Array.isArray(pair[1]) ? pair[1] : [];
      list.forEach(function (item, i) {
        events.push(normalizeEvent(item, i, pair[0], config));
      });
    });
    var shown = events.slice(0, config.maxEvents);
    var meta = raw.meta && typeof raw.meta === "object" ? raw.meta : {};
    return Object.freeze({
      kind: kind,
      executionId: executionId,
      events: shown,
      total: events.length,
      truncated: events.length > shown.length,
      correlationId: safeId(raw.correlationId) ||
        safeId(meta.correlationId) ||
        safeId(metadata.correlation_id),
      contextEntries: metadataEntries(metadata),
    });
  }
  function groupEvents(events) {
    var groups = [], by = {};
    events.forEach(function (event) {
      if (!by[event.category]) {
        by[event.category] = { id: event.category,
          label: event.categoryLabel, items: [] };
        groups.push(by[event.category]);
      }
      by[event.category].items.push(event);
    });
    return groups.map(function (g) {
      return Object.freeze({ id: g.id, label: g.label, items: g.items });
    });
  }
  function summaryOf(model) {
    if (!model) { return null; }
    var counts = {};
    model.events.forEach(function (e) {
      counts[e.category] = (counts[e.category] || 0) + 1;
    });
    var confidences = model.events.map(function (e) {
      return e.confidence;
    }).filter(function (v) { return v !== null; });
    return Object.freeze({
      total: model.total,
      shown: model.events.length,
      counts: counts,
      confidenceCount: confidences.length,
      confidenceMin: confidences.length
        ? Math.min.apply(null, confidences) : null,
      confidenceMax: confidences.length
        ? Math.max.apply(null, confidences) : null,
      successCount: model.events.filter(function (e) {
        return e.success === true;
      }).length,
      appliedCount: model.events.filter(function (e) {
        return e.applied === true;
      }).length,
      truncated: model.truncated,
    });
  }
  function mapError(error) {
    var status = error && Number.isInteger(error.status)
      ? error.status : null;
    var kind = error && typeof error.kind === "string" ? error.kind : null;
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
      key: key, status: status, message: ERRORS[key],
      correlationId: safeId(error && error.correlationId),
      executionId: safeId(error && error.executionId),
      retryable: ["timeout", "unavailable", "network", "server"]
        .indexOf(key) >= 0,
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
  function createController(options) {
    options = options || {};
    var kind = options.kind;
    if (!KINDS[kind]) { throw new Error("tipo de visualização inválido"); }
    var config = validateConfig(options.config || {});
    var apiClient = options.apiClient || null;
    var auth = options.auth || null;
    var onChange = typeof options.onChange === "function"
      ? options.onChange : function () {};
    var state = { viewState: "idle", executionId: null, model: null,
      error: null, busy: false, refreshing: false, selectedKey: null,
      expandedKeys: {}, collapsedGroups: {}, lastUpdatedAt: null };
    var seq = 0, abort = null;
    function canRead() {
      return !auth || typeof auth.hasScope !== "function" ||
        auth.hasScope("read");
    }
    function snapshot() {
      var selected = null;
      (state.model ? state.model.events : []).forEach(function (e) {
        if (e.key === state.selectedKey) { selected = e; }
      });
      return Object.freeze({
        kind: kind, label: KINDS[kind].label,
        viewState: state.viewState, executionId: state.executionId,
        model: state.model,
        events: state.model ? state.model.events : [],
        groups: state.model ? groupEvents(state.model.events) : [],
        summary: summaryOf(state.model), error: state.error,
        busy: state.busy, refreshing: state.refreshing,
        selectedEvent: selected,
        selectedKey: selected ? selected.key : null,
        expandedKeys: Object.assign({}, state.expandedKeys),
        collapsedGroups: Object.assign({}, state.collapsedGroups),
        correlationId: state.model ? state.model.correlationId : null,
        lastUpdatedAt: state.lastUpdatedAt,
      });
    }
    function emit() { onChange(snapshot()); }
    function fail(error) {
      var mapped = mapError(error);
      state.error = mapped; state.busy = false; state.refreshing = false;
      if (["authentication", "authorization", "not_found"]
          .indexOf(mapped.key) >= 0) {
        state.model = null; state.selectedKey = null;
      }
      state.viewState = mapped.key === "unavailable" ? "unavailable"
        : mapped.key === "not_found" ? "not_found" : "error";
      emit();
      return snapshot();
    }
    function load(executionId, refresh) {
      var id = safeId(executionId);
      seq += 1;
      var mySeq = seq;
      if (abort && typeof abort.abort === "function") { abort.abort(); }
      abort = null;
      state.executionId = id; state.error = null;
      if (!id) {
        state.model = null; state.viewState = "idle"; state.busy = false;
        emit();
        return Promise.resolve(snapshot());
      }
      if (!canRead()) {
        return Promise.resolve(fail(
          { kind: "authorization", status: 403, executionId: id }));
      }
      if (!apiClient || typeof apiClient[KINDS[kind].method] !== "function") {
        state.model = null; state.viewState = "unavailable";
        state.error = mapError(
          { kind: "infrastructure", status: 503, executionId: id });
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
      return Promise.resolve().then(function () {
        return apiClient[KINDS[kind].method](id, callOptions);
      }).then(function (raw) {
        if (mySeq !== seq) { return snapshot(); }
        var model = normalizeModel(raw, id, kind, config);
        state.model = model; state.busy = false; state.refreshing = false;
        state.error = null;
        state.viewState = model.events.length ? "ready" : "empty";
        state.lastUpdatedAt = new Date().toISOString();
        if (!model.events.some(function (e) {
          return e.key === state.selectedKey;
        })) {
          state.selectedKey = model.events.length
            ? model.events[0].key : null;
        }
        emit();
        return snapshot();
      }).catch(function (error) {
        if (mySeq !== seq) { return snapshot(); }
        return fail(error);
      });
    }
    return Object.freeze({
      getState: snapshot,
      load: function (id) { return load(id, false); },
      refresh: function () {
        return state.executionId ? load(state.executionId, true)
          : Promise.resolve(snapshot());
      },
      stop: function () {
        seq += 1;
        if (abort && typeof abort.abort === "function") { abort.abort(); }
        state.busy = false; state.refreshing = false;
      },
      select: function (key) { state.selectedKey = key; emit(); },
      toggleEvent: function (key) {
        state.selectedKey = key;
        state.expandedKeys[key] = !state.expandedKeys[key];
        emit();
      },
      expandAll: function () {
        snapshot().events.forEach(function (e) {
          state.expandedKeys[e.key] = true;
        });
        emit();
      },
      collapseAll: function () { state.expandedKeys = {}; emit(); },
      toggleGroup: function (id) {
        state.collapsedGroups[id] = !state.collapsedGroups[id];
        emit();
      },
    });
  }
  return Object.freeze({
    KINDS: KINDS, CATEGORIES: CATEGORIES, VIEW_STATES: VIEW_STATES,
    validateConfig: validateConfig, sanitizeContent: sanitizeContent,
    metadataEntries: metadataEntries, normalizeModel: normalizeModel,
    groupEvents: groupEvents, summaryOf: summaryOf, mapError: mapError,
    formatTimestamp: formatTimestamp, createController: createController,
    createLearningController: function (o) {
      o = o || {}; o.kind = "learning"; return createController(o);
    },
    createEvolutionController: function (o) {
      o = o || {}; o.kind = "evolution"; return createController(o);
    },
  });
});
