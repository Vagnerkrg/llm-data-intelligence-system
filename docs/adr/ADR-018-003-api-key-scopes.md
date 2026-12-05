# ADR-018-003 - API Key Scopes

## Status

Accepted

## Date

2026-12-05

---

# Context

Issue #171 authenticated every `/api/v1/*` request with a single shared
key (`LLM_API_KEY`), and the `ApiKey` value it returns already carries a
scope (`execute`). Authorization — who may do what — is the second half
of the V1.30 roadmap ("access governance for cognitive endpoints").

There is a real use case for a weaker key: a read-only client (a
dashboard, a monitoring job, a teammate reviewing an execution) should be
able to observe executions without being able to trigger new ones, which
consume compute. No new provider, no cost and no external service are
needed for that: a second, optional environment variable is enough
(design decision recorded in issue #174; no owner input required).

This is the third capability of the V1.30 — Security & Governance
milestone (GitHub issue #174), and it depends on #171 (authentication)
and #173 (the canonical 403 `FORBIDDEN` envelope now carries the
insufficient-scope denial).

---

# Problem

- One key opens everything: any holder of the key can trigger new
  cognitive executions, not just observe them.
- There is no way to hand out a safe, limited credential for read-only
  consumers.

---

# Decision

Two keys, two scopes, resolved by the same dependency.

```text
Client -- X-API-Key --> verify_api_key --> ApiKey(scope)
                          |                    |
                    LLM_API_KEY -> "execute"   +-- GET /api/v1/executions/... (any scope)
                    LLM_API_KEY_READONLY -> "read"  +-- POST /api/v1/ask (execute only)
```

1. **Keys:** the full-access key comes from `LLM_API_KEY` (as in #171);
   the read-only key comes from the new optional `LLM_API_KEY_READONLY`.
   Both are read from the environment at request time; no key is ever
   committed (`.env` is gitignored, `.env.example` carries placeholders).
2. **Resolution order:** the presented key is compared against the full
   key first, then against the read-only key. If both variables hold the
   same value (misconfiguration), the full key wins and the scope is
   `execute`. Both comparisons use `secrets.compare_digest`.
3. **Fail closed (unchanged from #171):** if `LLM_API_KEY` is not
   configured, every `/api/v1/*` request answers 503
   `SERVICE_UNAVAILABLE` — even if a read-only key is configured. The
   full key is the service's primary credential; a deployment with only
   a read-only key is not a supported configuration.
4. **Scope enforcement:** `POST /api/v1/ask` requires the `execute`
   scope through a new dependency, `require_execute_scope`, which depends
   on `verify_api_key` and raises 403 `FORBIDDEN` when the scope is
   `read`. All `GET /api/v1/executions/...` endpoints keep depending on
   `verify_api_key` directly and accept either scope.
5. **Denial message:** a read-only key calling `POST /api/v1/ask`
   receives 403 with the message "The API key does not have permission
   to perform this operation." It does not reveal which keys exist, how
   many exist, or which scope the presented key has.
6. **Unconfigured read-only key:** when `LLM_API_KEY_READONLY` is not
   set, only the full key exists and behavior is identical to #171.
7. **No key material ever leaves the server:** error messages and logs
   never echo the presented or the expected keys (as in #171).

---

# Motivation

- The smallest mechanism that separates "can trigger work" from "can
  observe work", reusing the dependency and the `ApiKey` scope that #171
  already created.
- A dependency (not middleware) keeps the enforcement exactly on the
  endpoint that needs it: only `POST /api/v1/ask` consumes compute.
- Test apps that override `verify_api_key` with an `execute` scope keep
  working unchanged, because `require_execute_scope` depends on
  `verify_api_key` and the override applies to the nested dependency.

---

# Responsibility Boundaries

## `src/api/auth.py`

Owns:

- key resolution from the environment (both variables);
- constant-time comparison and the 401 / 403 / 503 decision;
- the `ApiKey` value (scope) handed to route handlers;
- `require_execute_scope`, the execute-only gate.

It does not own rate limiting (#175), audit logging (#172) or the
canonical error envelope (#173).

## `src/api/routes.py`

Owns which endpoints require which scope: `POST /api/v1/ask` requires
`execute`; the `GET` endpoints require any valid key.

## Tests

Own authentication of their own requests: isolated test apps configure
both keys through the environment, and the dedicated auth test module
covers the four combinations (full key, read-only key, read-only key
unconfigured, no key configured).

---

# Compatibility With #171 / #173

- With only `LLM_API_KEY` configured, behavior is identical to #171:
  the full key works everywhere, anything else is 401/403/503 as before.
- The 403 for insufficient scope uses the canonical envelope from #173
  (`payload["error"]["code"] == "FORBIDDEN"`).
- The OpenAPI schema is unchanged (the new dependency takes no
  parameters).

---

# Consequences

- Operators who want a read-only credential set `LLM_API_KEY_READONLY`
  and hand that key to observers; revoking it is a restart with the
  variable unset or rotated.
- A read-only key can still read every execution trace, cognitive state,
  memory, knowledge, learning and evolution observation — read-only
  means "no new executions", not "no access to data". Finer-grained
  read scopes belong to a later milestone, not to V1.30.
- There is still no per-client identity: two clients sharing the
  read-only key are indistinguishable. Per-client keys belong to the
  V1.32 cloud track.

---

# Risks And Controls

- **Key committed by accident:** `.env` is gitignored; `.env.example`
  holds only placeholders; the V1.29 audit found zero secrets in the
  repository.
- **Timing attacks:** `secrets.compare_digest` on both comparisons.
- **Scope bypass through test overrides:** the override mechanism is
  test-only; in production there is no override, and the scope check
  runs on every `POST /api/v1/ask`.
- **Read-only key used to trigger work:** `require_execute_scope`
  raises before the route handler runs, so no execution is created.
- **Misconfiguration (same value in both variables):** the full key
  wins, so the key silently grants execute. Operators must use distinct
  values; this is documented in `.env.example`.

---

# Validation Strategy

- `tests/test_api/test_api_key_auth.py` (extended): read-only key on
  GET → 200; read-only key on POST → 403 `FORBIDDEN`; full key on POST
  → 200 with the read-only key configured; read-only key unconfigured
  → 403 on POST with the full key still working; `verify_api_key`
  returns scope `read` for the read-only key.
- Full test suite keeps passing (baseline: 1,313 passing after #173;
  the 6 Hugging Face rate-limit failures are environmental).

---

# Alternatives Considered

## Alternative 1 - One key per endpoint group in the router

Rejected.

Reason:

Hard-coding key names per route duplicates the resolution logic and
makes a third scope harder to add. A scope carried by the `ApiKey`
value keeps the decision in one place (`auth.py`).

## Alternative 2 - Read-only enforced by middleware checking the path

Rejected.

Reason:

Middleware would have to parse paths and methods to decide, which is
fragile and bypasses the dependency model the project already uses. A
per-route dependency keeps the rule next to the route it protects.

## Alternative 3 - JWT with scopes

Rejected.

Reason:

Same reasoning as in ADR-018-001: no identity provider exists, and JWT
would add token issuance and validation for a single-operator
deployment. Scoped API keys are the standard mechanism here.

---

# Status

ADR Accepted.

Next steps:

- implement #174 (this ADR);
- implement #175 (rate limiting and security headers);
- implement #172 (audit-ready security logging).
