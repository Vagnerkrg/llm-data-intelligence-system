# ADR-018-005 - Security Audit Logging

## Status

Accepted

## Date

2026-12-05

---

# Context

Issues #171/#173/#174/#175 decide who may call the API, how errors are
answered and how often a key may call — but until now none of those
decisions left a trace. A denied key, a rate-limit hit or a scope
violation vanished without a record, so there was no way to answer
"who tried what, when, and what happened" after the fact.

This is the fifth and last capability of the V1.30 — Security &
Governance milestone (GitHub issue #172), the "audit-ready security
controls" bullet of the roadmap (Phase 19). It depends on #171 (auth),
#174 (scopes) and #175 (rate limiting): it observes the decisions those
issues make, without changing any of them.

---

# Problem

- Security-relevant API events are not recorded anywhere: no log line
  for a missing key, an invalid key, an unconfigured key, a scope
  denial or a rate-limit rejection.
- Any logging added here must never record key material: not the
  presented key, not the expected key, not even a substring of either.

---

# Decision

A new module, `src/api/security_audit.py`, emits one structured audit
event per security decision, through the project's existing
`StructuredLogger` (JSON lines: `{"timestamp", "level", "event", ...}`).

## Events

```text
auth.success                 outcome allowed   (valid key)
auth.missing_key             outcome denied    (no key presented, 401)
auth.invalid_key             outcome denied    (key matches nothing, 403)
auth.unconfigured            outcome denied    (LLM_API_KEY not set, 503)
authz.insufficient_scope     outcome denied    (read-only key on POST /api/v1/ask, 403)
rate_limit.exceeded          outcome denied    (quota exhausted, 429)
```

## Fields

Every event records:

- `timestamp`: UTC ISO-8601, set by the event itself (not only by the
  log formatter), so the audit record is self-contained;
- `event`: one of the types above;
- `outcome`: `allowed` or `denied`;
- `path`: the request path (`/api/v1/ask`, ...), or `null` when the
  decision is made without a request (direct calls in tests);
- `method`: the HTTP method, or `null`;
- `execution_id`: from the path (`/api/v1/executions/{id}/...`) when
  present, else `null`;
- `correlation_id`: from the `X-Correlation-Id` request header when
  the client sends one, else `null`;
- `key_id`: `"full"` or `"readonly"` — the identity of a *resolved*
  key only. Denials for keys that matched nothing carry no `key_id`;
- `key_present`: whether an `X-API-Key` header was sent at all.

## Levels

Allowed events are logged at INFO; denied events at WARNING, so an
operator can filter on warnings to see every denied attempt.

## Wiring

One helper, `log_security_event(...)`, is called from exactly three
places — the auth dependency (`verify_api_key`), the scope gate
(`require_execute_scope`) and the rate limiter (`check_rate_limit`).
No log call is duplicated. The three functions take the `Request` as an
optional parameter (`request: Request | None = None`): FastAPI injects
it on real requests, and direct calls in tests keep working without
one.

## What is never logged

The presented key, the expected key, or any substring of either. The
only key-related facts in an event are `key_id` (an identity, not
material) and `key_present` (a boolean). Tests assert the real test
key values never appear in any captured log line.

## On `python-json-logger`

Issue #172 notes that `python-json-logger` is in `requirements.txt`.
It is a declared dependency, but no code in the project imports it:
the structured logging actually in use is the hand-rolled
`StructuredLogger` (`src/logging/structured_logger.py`), which renders
JSON lines. The audit events follow that existing pattern. Switching
the whole logging setup to the `JsonFormatter` is out of scope for
this issue.

---

# Motivation

- One helper and one logger keep the audit trail consistent: every
  security decision looks the same, so it can be parsed, filtered and
  alerted on with a single shape.
- Logging at the decision point (the dependency) records the decision
  exactly once, with the context that only the dependency has.
- JSON lines slot into the log pipeline the project already has; no
  new service, no new cost.

---

# Responsibility Boundaries

## `src/api/security_audit.py`

Owns:

- the event types and the field contract;
- the single logging helper;
- the guarantee that no key material is ever logged.

It does not own the decisions themselves.

## `src/api/auth.py`

Owns the four auth events (success, missing, invalid, unconfigured)
and the scope-denial event, emitted from `verify_api_key` and
`require_execute_scope`.

## `src/api/rate_limit.py`

Owns the rate-limit event, emitted from `check_rate_limit`.

## Tests

Own the assertions: one event per flow (401/403/429/scope denial),
the field contract, and the absence of key material in the logs.

---

# Compatibility With #171 / #173 / #174 / #175

- No response, status code or error body changes: logging is
  side-effect only.
- The `Request` parameter added to the three dependencies is optional,
  so direct calls in existing tests keep working.
- The OpenAPI schema is unchanged.

---

# Consequences

- Operators can answer "who tried what" from the logs: filter the
  `llm.security_audit` logger by `event` or by `outcome: denied`.
- A successful request logs exactly one event (`auth.success`); a
  denied request logs exactly one event for the decision that denied
  it (auth, scope or rate limit — whichever fired first).
- Logs grow by one line per API request. At the default rate limit
  (60/min/key) that is bounded and small; if volume ever matters, the
  success event can be sampled later without changing the contract.
- The audit log is only as durable as the log pipeline: the events go
  to the same handlers as the rest of the application logs.

---

# Risks And Controls

- **Key material in logs:** the helper only ever receives identities
  (`key_id`) and booleans (`key_present`); the raw key is never passed
  to it. Tests assert the test key values never appear in captured
  logs.
- **Duplicate or missing events:** the dependency cache runs
  `verify_api_key` once per request, so `auth.success` is emitted
  exactly once; each denial raises immediately, so exactly one denial
  event fires.
- **Logging breaking requests:** the helper only formats JSON and
  calls `logger.info`/`logger.warning`; if logging itself failed, the
  exception would surface in the dependency instead of being silently
  swallowed. That is accepted: a logging failure is a server problem
  and should be visible.
- **Clock skew:** timestamps are UTC ISO-8601 from the server clock;
  audit correlation across services assumes synchronized clocks.

---

# Validation Strategy

- `tests/test_api/test_security_audit.py` (new): one audit event per
  flow (401 missing key, 403 invalid key, 200 valid key, 403 scope
  denial, 429 rate limit, 503 unconfigured key); field contract
  (timestamp, event, outcome, path, method, execution_id when
  present); no test key value appears in any captured log line.
- Full test suite keeps passing (baseline: 1,327 passing after #175;
  the 6 Hugging Face rate-limit failures are environmental).

---

# Alternatives Considered

## Alternative 1 - Log from middleware

Rejected.

Reason:

Middleware runs before the route dependencies and cannot know the
auth decision (which key resolved, which scope was denied) without
re-implementing the auth logic. Logging at the decision point records
the decision exactly once, with its real context.

## Alternative 2 - Configure python-json-logger as the formatter

Rejected.

Reason:

No code uses it today, and adopting it would reconfigure logging for
the whole application (handlers, files, formats) inside a security
issue. The audit events follow the `StructuredLogger` pattern already
in use; a logging-setup migration is a separate decision.

## Alternative 3 - Audit events in a database table

Rejected.

Reason:

It needs a store, a schema and retention rules for a single-instance
deployment. Log lines are the project's existing observability channel
and are enough for V1.30.

---

# Status

ADR Accepted.

Next steps:

- implement #172 (this ADR);
- V1.30 — Security & Governance is complete: #171, #173, #174, #175,
  #172. The next milestone work is the V1.32 cloud track (issues
  #150–#164), which needs owner decisions (provider, costs, keys)
  before it starts.
