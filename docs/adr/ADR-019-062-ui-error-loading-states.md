# ADR-019-062 — UI Error & Loading States

Status: proposed.

Decision: a single vanilla `frontend/states.js` layer owns the UI
state model, transitions, safe error mapping, bounded manual retry
and accessible state components for shell/query/execution/trace/
memory/knowledge/learning/evolution/history. Fixed safe copy only;
no backend/internal message, stack, secret or credential is rendered.
Empty, unavailable and error stay distinct; 401 ≠ 403; timeout ≠
server error. No new dependency, works offline on-premise and SaaS,
cost 0.0. A declared-evidence gate (`src/ui_states/`) tracks the
issue criteria; ready requires fresh independent approval and
declared #102/#103/#105–#110/V1.29/V1.30 validation.

Consequences: the shell installs the global boundary, maps API
client errors through this layer and exposes the region model to
every view surface; views still render their own declared states
until migrated to region snapshots, and live validation against a
deployed backend (400/422/401/403/404/429/5xx, network, timeout,
cancellation, keyboard/screen-reader/responsive) remains required
before any gate declaration. Ready never proves that validation.
