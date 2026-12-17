# ADR-019-059 — Memory & Knowledge Views (#108)
Status: proposed (staging; integration pending authorization)
## Decision
Vanilla `frontend/memory-knowledge.js` controllers consume only API Client `getMemory()`/`getKnowledge()`, reflect read authorization, sanitize/truncate content, group by declared origin, optionally order by declared relevance, paginate client-side and expose loading/empty/unavailable/error states. No direct memory/vector/knowledge/database access and no invented relevance, source, timestamp or content.
## Consequences
Works offline on-premise and as static SaaS frontend, provider-neutral, cost 0.0. Backend contract fields must be validated live before gate declaration; knowledge content is shown only if present in declared metadata because the #103 model does not publish a content field.

CI note: deploy development failed once with all code checks green; retriggering to confirm infra flakiness before merge.
