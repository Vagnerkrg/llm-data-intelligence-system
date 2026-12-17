# UI Error & Loading States (#111)

One explicit model for every async region: `idle → loading →
success | empty | partial | unavailable | error | timeout |
cancelled`, with `error|timeout|unavailable → retry → loading`.
Empty (request succeeded, no data), unavailable (resource/connection
not available) and error are distinct; 401 differs from 403; timeout
differs from server error. `frontend/states.js` provides the
region controller, bounded retry policy (capped attempts, backoff
with ceiling, non-retryable categories never retry), API/HTTP error
mapping to fixed safe copy, and accessible loading/skeleton/spinner,
error, empty, partial, unavailable, timeout and cancelled components
(textContent only, role=status/alert, aria-live, keyboard-reachable
retry, responsive, reduced-motion). Backend/internal messages, stack
traces, secrets and credentials are never copied into the UI; only a
validated opaque correlation id may be shown. Partial data stays
visible and labelled when a refresh fails. The shell installs the
global error boundary and maps API-client errors through this layer;
view states (#105–#110) map onto this model via `mapViewState`;
views still render their own declared states until migrated to
region snapshots, so no live compatibility is claimed yet. Backend remains source of truth and the API Client (#103)
remains responsible for communication and its own bounded retries —
manual retry here re-invokes the view load, it does no I/O itself.

Configuration: `uiRetryMaxAttempts` (1–5, default 3),
`uiRetryBaseDelayMs` and `uiRetryMaxDelayMs` bound manual retry;
secret-like config keys are rejected. Honest gap: serving
`frontend/` statically remains #257, and the declared-evidence
gate (`/api/v1/ui-states/*`) starts at insufficient data.
