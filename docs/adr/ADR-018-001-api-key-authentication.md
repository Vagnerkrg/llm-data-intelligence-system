# ADR-018-001 - API Key Authentication

## Status

Accepted

## Date

2026-12-05

---

# Context

V1.29 delivered the API / UI Contract Layer with no authentication on any
endpoint. Any caller able to reach the service can trigger cognitive
executions (`POST /api/v1/ask`) and read execution traces, cognitive state,
memory, knowledge, learning and evolution observations.

The V1.29 audit (2026-12-05) confirmed the API surface, the error taxonomy
and the test suite (1,303 tests collected, 1,297 passing). It also confirmed
that `src/api/error_handlers.py` already defines the 401/403 taxonomy
(`AUTHENTICATION_REQUIRED`, `FORBIDDEN`) and sanitizes sensitive keys from
error responses — but the handlers are not registered in the app yet
(follow-up issue #173).

V1.30 — Security & Governance (README roadmap, Phase 19) starts here: this
is the first capability of the milestone (GitHub issue #171).

---

# Problem

The API surface exposed in V1.29 has no access control:

- there is no way to distinguish an authorized client from any other caller;
- there is no fail-closed behavior when authentication is misconfigured;
- every `/api/v1/*` endpoint is equally open, including the ones that trigger
  new executions and therefore consume compute.

Without authentication, authorization (#174), policy enforcement (#175) and
audit logging (#172) have nothing to build on.

---

# Decision

Protect all `/api/v1/*` endpoints with a single shared API key.

```text
Client -- X-API-Key --> verify_api_key --> route handler
```

1. **Key storage:** the expected key is read from the `LLM_API_KEY`
   environment variable at request time. No key is ever committed;
   `.env` is gitignored and `.env.example` carries only a placeholder.
2. **Transport:** FastAPI `APIKeyHeader(name="X-API-Key", auto_error=False)`,
   so the scheme is documented in OpenAPI and the dependency controls the
   error itself.
3. **Dependency:** `verify_api_key` in `src/api/auth.py`, applied to all 8
   `/api/v1/*` endpoints in `src/api/routes.py`. It returns an `ApiKey`
   value carrying the granted scope (`execute` for the full key; the
   read-only scope is added by #174).
4. **Failure modes (fail closed):**
   - key not configured (`LLM_API_KEY` unset) → 503 `SERVICE_UNAVAILABLE`;
   - key missing from the request → 401 `AUTHENTICATION_REQUIRED`;
   - key present but invalid → 403 `FORBIDDEN`.
5. **Error shape:** the dependency raises `HTTPException` with
   `detail={"error": "<CODE>", "message": "..."}`, following the existing
   route pattern. The canonical error envelope is applied by the handlers
   registered in #173.
6. **Comparison:** constant time (`secrets.compare_digest`).
7. **Legacy endpoint:** `POST /ask` stays unprotected by design. It is
   deprecated and documented as such; protecting it would break existing
   consumers without a migration path.
8. **No key material ever leaves the server:** error messages and logs never
   echo the presented or the expected key.

---

# Motivation

- A single shared key is the smallest mechanism that closes the open API
  without an identity provider, a database, or an external service.
- Reading the key from the environment at request time keeps tests able to
  configure it per test (via `monkeypatch`) and operators able to rotate it
  with a restart.
- A dependency (not middleware) keeps the legacy `/ask` endpoint
  unprotected and lets #174 require different scopes per route.
- The `ApiKey` return value already carries a scope, so #174 extends the
  same dependency instead of replacing it.

---

# Responsibility Boundaries

## `src/api/auth.py`

Owns:

- key resolution from the environment;
- constant-time comparison;
- the 401 / 403 / 503 decision;
- the `ApiKey` value (scope) handed to route handlers.

It does not own rate limiting (#175), audit logging (#172) or the canonical
error envelope (#173).

## `src/api/routes.py`

Owns which endpoints require authentication (all `/api/v1/*`, none of the
legacy surface).

## `src/api/app.py`

Owns handler registration (done in #173, not here).

## Tests

Own authentication of their own requests: isolated test apps override
`verify_api_key` with a stub, and the dedicated auth test module configures
a test key through the environment.

---

# Compatibility With V1.29

- With a valid key, behavior is unchanged: the same handlers run, the same
  responses are produced.
- Existing API tests keep passing through a dependency override for
  `verify_api_key` in their test-app builders.
- The OpenAPI schema gains the `X-API-Key` security scheme; no path is
  added or removed.

---

# Consequences

- Operators must set `LLM_API_KEY` before the v1 API answers: without it,
  every `/api/v1/*` request returns 503.
- A single shared key means rotation is a restart with a new environment
  value, and there is no per-client identity. Per-client keys and
  distributed enforcement belong to the V1.32 cloud track, not to V1.30.
- The legacy `/ask` endpoint remains open until it is deprecated and
  removed in a later milestone.

---

# Risks And Controls

- **Key committed by accident:** `.env` is gitignored; `.env.example` holds
  only a placeholder; the V1.29 audit found zero secrets in the repository.
- **Timing attacks:** `secrets.compare_digest` on every comparison.
- **Key leakage in errors or logs:** the dependency never includes key
  material in messages, and `error_handlers._sanitize` strips sensitive
  keys from error details.
- **Misconfiguration goes unnoticed:** fail-closed 503 makes a missing key
  visible immediately instead of silently leaving the API open.

---

# Validation Strategy

- `tests/test_api/test_api_key_auth.py`: no header → 401; wrong key → 403;
  valid key → 200 on `POST /api/v1/ask` and on a
  `GET /api/v1/executions/{id}/...`; unconfigured key → 503; legacy `/ask`
  works without a key; error bodies never contain key material.
- Full test suite keeps passing (baseline: 1,297 passing from the V1.29
  audit; the 6 Hugging Face rate-limit failures are environmental).

---

# Alternatives Considered

## Alternative 1 - OAuth2 / JWT

Rejected.

Reason:

No identity provider exists in the platform, and JWT would add token
issuance, validation and key management for a single-operator deployment.
An API key is the standard mechanism for service-to-service access here.

## Alternative 2 - Authentication middleware

Rejected.

Reason:

Middleware would protect the legacy `/ask` endpoint as well and would make
per-route scopes (#174) harder to express. A per-route dependency keeps
the protection exactly where the contract requires it.

## Alternative 3 - API key in a query parameter

Rejected.

Reason:

Keys in URLs leak into access logs, browser history and referers. A header
keeps the key out of the request line.

---

# Status

ADR Accepted.

Next steps:

- implement #171 (this ADR);
- implement #173 (canonical error handlers) so 401/403 use the canonical
  envelope;
- implement #174 (read-only key scope);
- implement #175 (rate limiting and security headers);
- implement #172 (audit-ready security logging).
