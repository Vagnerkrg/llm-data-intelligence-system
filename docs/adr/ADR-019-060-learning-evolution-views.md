# ADR-019-060 — Learning & Evolution Views (#109)
Status: proposed (staging; integration pending authorization)
## Decision
Vanilla `frontend/learning-evolution.js` controllers consume only API Client `getLearning()`/`getEvolution()` (signals/outcomes; decisions/adaptations), reflect read authorization, sanitize content, group events by category and expose loading/empty/unavailable/error states. Knowledge updates, evolution history, risk, status, evaluation relationship and before/after render only when declared in metadata/provenance/result, because the #103 contract publishes no dedicated fields for them.
## Consequences
Works offline on-premise and as static SaaS frontend, provider-neutral, cost 0.0. Backend contract fields must be validated live before gate declaration; no signal, decision, risk or result is ever fabricated.
