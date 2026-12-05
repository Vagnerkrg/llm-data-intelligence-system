# ADR-018-002 - Canonical Error Handlers

## Status

Accepted

## Date

2026-12-05

---

# Context

V1.29 defined a canonical public error format in `src/api/error_handlers.py`
(`{"error": {"code", "category", "message", "severity", ...}}`) with a
status-to-code taxonomy (401 → `AUTHENTICATION_REQUIRED`,
403 → `FORBIDDEN`, 404 → `RESOURCE_NOT_FOUND`, and so on) and sanitization
of sensitive keys from error details. The V1.29 audit (2026-12-05)
confirmed the taxonomy exists — and that it is never used: `src/api/app.py`
only includes the router, so in production the app falls back to
FastAPI/Starlette default error bodies (`{"detail": ...}`). The taxonomy
existed only on paper.

Issue #171 (API key authentication, merged as PR #176) made this gap
visible: the auth dependency raises 401/403/503 with the route-level
`detail={"error": "<CODE>", "message": "..."}` shape, and the real app
returned that legacy shape instead of the canonical envelope.

This is the second capability of the V1.30 — Security & Governance
milestone (GitHub issue #173), and it depends on #171: once the handlers
are registered, the 401/403 from the auth dependency automatically use
the canonical codes.

---

# Problem

- Error responses from the real app do not follow the format the project
  itself defines: clients see FastAPI's default `{"detail": ...}` body.
- The 401/403 raised by the auth dependency do not carry the canonical
  codes (`AUTHENTICATION_REQUIRED`, `FORBIDDEN`) in the canonical place.
- Nothing guarantees that an unexpected exception never leaks a traceback
  or an internal detail to the client.

---

# Decision

Register the five handlers that already exist in
`src/api/error_handlers.py` in `src/api/app.py`, with no change to the
handlers themselves:

```text
APIException              -> api_exception_handler
RequestValidationError    -> validation_exception_handler
Starlette HTTPException   -> http_exception_handler
ApplicationException      -> application_exception_handler
Exception                 -> generic_exception_handler
```

1. **Registration only:** this issue wires the existing handlers into the
   app. The handler code, the taxonomy and the sanitization are unchanged
   from V1.29.
2. **Canonical envelope:** every error from the real app is now
   `{"error": {"code", "category", "message", "severity",
   "execution_id", "correlation_id", "details"}}`. The legacy
   `{"detail": ...}` body disappears from the real app.
3. **Code mapping:** the `http_exception_handler` maps HTTP status to the
   canonical code (400 `BAD_REQUEST`, 401 `AUTHENTICATION_REQUIRED`,
   403 `FORBIDDEN`, 404 `RESOURCE_NOT_FOUND`, 409 `RESOURCE_CONFLICT`,
   422 `VALIDATION_ERROR`, 500 `INTERNAL_ERROR`, 502 `UPSTREAM_ERROR`,
   503 `SERVICE_UNAVAILABLE`, 504 `TIMEOUT`). Statuses outside the map
   use `API_ERROR`.
4. **Route-level specific codes are normalized:** a route that raises
   `HTTPException` with `detail={"error": "EXECUTION_NOT_FOUND"}` is
   answered with the canonical `RESOURCE_NOT_FOUND` code. The specific
   code survives only in isolated route tests that build their own app
   without the handlers; in production the canonical code is the
   contract. This is the designed behavior of the V1.29 handler map, and
   the integration tests now pin `RESOURCE_NOT_FOUND`.
5. **Messages:** for `HTTPException` with a string detail, the message is
   that string; for a dict detail (the route pattern used by #171 and by
   the execution routes), the handler answers the generic message
   `"Request could not be processed."`. The code is always the canonical
   one; teaching the handler to read a `"message"` out of a dict detail
   is a future improvement, not part of this issue.
6. **No leakage:** `_sanitize` strips sensitive keys (password, token,
   api_key, secret, authorization, database_url, tracebacks, ...) from
   every error detail, and the generic handler answers 500
   `INTERNAL_ERROR` with a fixed safe message for any unexpected
   exception. Note on how FastAPI wires it: `app.add_exception_handler
   (Exception, ...)` is installed by FastAPI as the
   `ServerErrorMiddleware` handler, not on `ExceptionMiddleware` — the
   client still receives the canonical 500 body, and the exception is
   re-raised server-side afterwards so the server can log it. Tests of
   the generic 500 path therefore use a `TestClient` with
   `raise_server_exceptions=False` and assert on the received body.

---

# Motivation

- The taxonomy was already written, tested in isolation
  (`test_error_handlers.py`, `test_error_handling.py`) and documented;
  registering it is the smallest step that makes it real.
- One envelope for every error lets clients parse failures with a single
  shape instead of guessing between `{"detail": ...}` and
  `{"error": ...}`.
- The generic handler is the safety net that guarantees no traceback or
  internal detail ever reaches a client, even for exceptions nobody
  anticipated.

---

# Responsibility Boundaries

## `src/api/app.py`

Owns handler registration (this issue). It does not own the handler logic
or the taxonomy.

## `src/api/error_handlers.py`

Owns the canonical envelope, the status-to-code map and the sanitization.
Unchanged by this issue.

## `src/api/auth.py` (#171)

Owns the 401 / 403 / 503 decision. Its `HTTPException` with a dict detail
is now rendered by `http_exception_handler` into the canonical envelope;
the code comes from the status map.

## `src/api/routes.py`

Owns which specific error each route raises. Route-level specific codes
(such as `EXECUTION_NOT_FOUND`) are normalized to the canonical code by
the registered handler in the real app.

## Tests

The integration tests use the real app, so they now assert the canonical
shape. Isolated route tests keep their own bare apps and keep pinning the
route-level specific codes.

---

# Compatibility With V1.29 / #171

- Success responses are unchanged.
- The real app's error bodies change from `{"detail": ...}` to
  `{"error": {...}}`. This is a breaking change for any client that parsed
  the default shape — intended: the canonical shape is the documented
  contract from V1.29.
- The auth tests from #171 now register the handlers in their test app
  and assert the canonical shape, so they keep describing what production
  returns.

---

# Consequences

- Clients must read errors from `payload["error"]["code"]`, not from
  `payload["detail"]`.
- A 404 for an unknown execution is `RESOURCE_NOT_FOUND` in production,
  even though the route raises the more specific `EXECUTION_NOT_FOUND`
  internally.
- The generic 500 handler hides the real exception from the client; the
  exception still needs server-side logging to be debuggable — that
  logging arrives with #172 (audit-ready security logging).

---

# Risks And Controls

- **Handler registration order:** Starlette resolves handlers by
  exception class MRO, so the specific handlers win over the generic
  `Exception` handler; `HTTPException` from FastAPI is a subclass of
  Starlette's, so it is covered by `http_exception_handler`.
- **A test still depending on the legacy shape:** verified by running the
  full suite; only `test_api_integration.py` used the real app's legacy
  shape and it was updated. Isolated route tests use bare apps and are
  unaffected.
- **Sensitive data in errors:** `_sanitize` runs on every detail, and the
  tests assert no traceback, key material or internal names leak.

---

# Validation Strategy

- `tests/test_api/test_canonical_errors.py` (new): canonical body for 401
  (no key), 403 (invalid key) and 503 (unconfigured key) through the real
  app; canonical 404 (`RESOURCE_NOT_FOUND`) and 422 (`VALIDATION_ERROR`)
  through the real app; unit tests for the 500 handlers
  (`generic_exception_handler` → `INTERNAL_ERROR`,
  `application_exception_handler` → `APPLICATION_ERROR`).
- `tests/test_api/test_api_integration.py`: `_assert_not_found_response`
  now asserts `payload["error"]["code"] == "RESOURCE_NOT_FOUND"`.
- `tests/test_api/test_api_key_auth.py` (#171): test app registers the
  handlers and asserts the canonical shape.
- Full test suite keeps passing (baseline: 1,306 passing after #171; the
  6 Hugging Face rate-limit failures are environmental).

---

# Alternatives Considered

## Alternative 1 - Change the handlers to preserve route-level codes

Rejected.

Reason:

The V1.29 handler map is the documented canonical contract, and issue
#173 explicitly requires `RESOURCE_NOT_FOUND` for 404. Preserving
specific codes would create a second, undocumented taxonomy. If the
specific codes are wanted in production later, that is a new ADR, not a
silent change inside this issue.

## Alternative 2 - Register the handlers as middleware

Rejected.

Reason:

Exception handlers are the Starlette-native mechanism for this, they are
already written as handlers, and middleware would run for every request
including successful ones for no benefit.

## Alternative 3 - Keep the legacy shape for backward compatibility

Rejected.

Reason:

The legacy shape was never a documented contract — it was FastAPI's
default leaking through because the handlers were never registered. The
canonical shape is the contract since V1.29; keeping both shapes would
leave clients guessing.

---

# Status

ADR Accepted.

Next steps:

- implement #173 (this ADR);
- implement #174 (read-only key scope);
- implement #175 (rate limiting and security headers);
- implement #172 (audit-ready security logging).
