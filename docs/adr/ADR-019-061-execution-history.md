# ADR-019-061 — Execution History (#110)
Status: proposed (staging; integration pending authorization)
## Decision
Vanilla `frontend/history.js` controller consumes only API Client `getExecutions()` with backend-owned pagination/sorting/filtering, reflects read authorization, sanitizes summaries and exposes loading/empty/unavailable/error states. Query/date filters require declared backend support in frontend configuration. While the contract has no list endpoint, `EXECUTIONS_LIST_UNSUPPORTED` renders unavailable; no history is fabricated and no route is invented.
## Consequences
Works offline on-premise and as static SaaS frontend, provider-neutral, cost 0.0. When the backend publishes the list contract, validate query parameter names, total/total_pages semantics and summary fields live before gate declaration.
