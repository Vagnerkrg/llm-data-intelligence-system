# ADR-018-004 - Rate Limiting and Security Headers

## Status

Accepted

## Date

2026-12-05

---

# Context

After #171 (authentication), #173 (canonical errors) and #174 (scopes),
the API still accepts unlimited requests from a valid key and sends no
security headers. A single key — full or read-only — can hammer the API
without restraint, and responses carry none of the standard headers that
protect clients from content sniffing, framing or caching of sensitive
data.

This is the fourth capability of the V1.30 — Security & Governance
milestone (GitHub issue #175), the "policy enforcement" bullet of the
roadmap (Phase 19).

---

# Problem

- No limit on how fast one API key can call the API: a runaway client
  (or a leaked key) can consume the service's compute without restraint.
- Responses carry no `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy` or `Cache-Control` headers.

---

# Decision

## Rate limiting: in-memory, per-key, fixed-window

A new module, `src/api/rate_limit.py`, exposes a `check_rate_limit`
dependency applied to all 8 `/api/v1/*` routes (the legacy `/ask`
endpoint stays unprotected by design, as in #171).

1. **Algorithm:** fixed window of 60 seconds, aligned to the wall
   clock (`window = int(time.time() // 60)`). The store is a dict
   `key_id -> (window, count)` guarded by a `threading.Lock`, so it is
   safe under the server's thread pool.
2. **Limit:** `LLM_API_KEY_RATE_LIMIT_PER_MINUTE`, read at request time,
   default 60. A missing, non-numeric or non-positive value falls back
   to 60.
3. **Per key, not global:** the bucket key is the resolved key identity
   (`ApiKey.key_id`: `"full"` or `"readonly"`, added to `auth.py` by
   this issue). The full key and the read-only key have independent
   counters.
4. **Order:** the limiter runs after authentication and after the scope
   check, because it depends on `verify_api_key` (and `POST /api/v1/ask`
   depends on `require_execute_scope`, which itself depends on
   `verify_api_key`). FastAPI's dependency cache runs `verify_api_key`
   once per request. Unauthenticated requests (401) and scope denials
   (403) never consume quota.
5. **Denial:** when the count reaches the limit, the dependency raises
   `HTTPException` 429 with `detail={"error": "TOO_MANY_REQUESTS"}` and
   a `Retry-After` header with the seconds until the window resets
   (at least 1). The canonical `http_exception_handler` maps 429 to
   code `TOO_MANY_REQUESTS`, category `rate_limit`, and passes the
   `Retry-After` header through to the response (added to
   `error_handlers.py` by this issue).
6. **Single instance only:** the store lives in process memory. A
   distributed limiter (Redis) is out of scope for V1.30 and belongs to
   the V1.32 cloud track. With several instances, each enforces its own
   limit.

## Security headers: middleware

A small middleware, `src/api/security_headers.py`
(`SecurityHeadersMiddleware`, registered in `src/api/app.py`), sets four
headers on every response the app sends — success and error alike:

```text
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Cache-Control: no-store
```

The middleware wraps the exception handlers (it is user middleware,
inside `ServerErrorMiddleware` and outside `ExceptionMiddleware`), so
error responses carry the headers too.

---

# Motivation

- A fixed window in memory is the smallest limiter that enforces the
  policy without a new service, a new cost or a new failure mode.
- Keying by resolved identity (not by IP, not global) matches the
  threat model: the API is key-authenticated, so the key is the
  accountable unit.
- Four static headers is the standard baseline; there is nothing to
  configure and nothing that can break a legitimate API client
  (API responses are never framed, sniffed or cached).

---

# Responsibility Boundaries

## `src/api/rate_limit.py`

Owns:

- the limit value (env var, default 60);
- the in-memory counters and the fixed-window math;
- the 429 decision and the `Retry-After` value;
- `reset_rate_limit_store()`, used by tests to keep the suite hermetic.

It does not own authentication (it depends on it), the error envelope
(`#173`) or the scope decision (`#174`).

## `src/api/security_headers.py`

Owns the four headers and nothing else.

## `src/api/auth.py`

Owns the key identity: `ApiKey` gains a `key_id` field (`"full"` /
`"readonly"`) so the limiter can bucket per key. Test overrides that
construct `ApiKey(scope="execute")` keep working through the default
`key_id="full"`.

## `src/api/error_handlers.py`

Owns the 429 mapping (`TOO_MANY_REQUESTS` / `rate_limit`) and passing
`HTTPException` headers (such as `Retry-After`) through to the
canonical response.

## `src/api/routes.py`

Owns where the limiter applies: every `/api/v1/*` route, next to the
auth dependency; the legacy `/ask` route is untouched.

## `src/api/app.py`

Owns middleware registration.

## Tests

The rate-limit store is process-global, so `tests/conftest.py` resets
it before every test (autouse fixture). Rate-limit tests use a small
limit through the environment variable.

---

# Compatibility With #171 / #173 / #174

- At the default limit of 60 requests per minute per key, normal use is
  unaffected; only bursts above the limit see 429.
- The 429 uses the canonical envelope from #173
  (`payload["error"]["code"] == "TOO_MANY_REQUESTS"`).
- Error bodies are unchanged apart from the new 429 mapping and the
  header passthrough (only the limiter sets `Retry-After` today).
- The OpenAPI schema is unchanged (the new dependency takes no
  parameters).

---

# Consequences

- Operators tune the limit with `LLM_API_KEY_RATE_LIMIT_PER_MINUTE`;
  the limit is per key per instance, not per deployment.
- A burst that hits 429 must wait until the window resets; clients
  should honor the `Retry-After` header.
- The fixed window has a known edge: a client can send 60 requests at
  the end of one window and 60 more at the start of the next (120 in
  just over a minute). That burstiness is accepted for V1.30; a sliding
  window belongs to a later refinement if it ever matters.
- Restarting the service clears all counters.

---

# Risks And Controls

- **Limiter breaking the test suite:** the store is process-global and
  the suite makes many API calls. The conftest autouse fixture resets
  the store before every test, so no test can consume another test's
  quota.
- **Limiter breaking legitimate traffic:** the default (60/min/key) is
  generous for this API's interactive use, and it is configurable.
- **Wrong-key hammering:** requests with an invalid key are rejected
  with 403 before the limiter runs, so they never consume quota — and
  an attacker cannot exhaust a valid key's quota without holding the
  key.
- **Clock jumps:** the window is derived from wall-clock time; a large
  backward jump could merge windows. The service runs on a normal
  NTP-synced host; this is accepted.
- **Headers breaking clients:** the four headers are response-only
  metadata; no legitimate API client depends on their absence.

---

# Validation Strategy

- `tests/test_api/test_rate_limit.py` (new): burst above the limit →
  429 with `Retry-After` and canonical code `TOO_MANY_REQUESTS`; under
  the limit → 200; different keys have independent counters; security
  headers present on a success response (`GET /openapi.json`) and on an
  error response (404 from the real app).
- Full test suite keeps passing (baseline: 1,318 passing after #174;
  the 6 Hugging Face rate-limit failures are environmental).

---

# Alternatives Considered

## Alternative 1 - Sliding-window limiter

Rejected.

Reason:

More code (timestamps per request, pruning) for a smoother edge that
V1.30 does not need. The fixed window is easy to reason about and to
test; a sliding window can replace it later without changing the
contract (429 + `Retry-After`).

## Alternative 2 - Redis-backed distributed limiter

Rejected.

Reason:

It needs a Redis service (cost, operations, a new failure mode) for a
single-instance deployment. The issue explicitly scopes V1.30 to
in-memory; distribution belongs to the V1.32 cloud track.

## Alternative 3 - Rate limiting in middleware by reading the header

Rejected.

Reason:

Middleware would have to re-implement key resolution (duplicating
`verify_api_key`) to know which key is calling. A dependency runs
after authentication and reuses the resolved `ApiKey`.

## Alternative 4 - Security headers via a reverse proxy

Rejected.

Reason:

There is no proxy in front of the service in this deployment, and
headers set by the app travel with it wherever it runs.

---

# Status

ADR Accepted.

Next steps:

- implement #175 (this ADR);
- implement #172 (audit-ready security logging).
