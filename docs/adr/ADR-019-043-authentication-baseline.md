# ADR-019-043 — Authentication baseline (issue #92)

## Context
Runtime API-key auth already exists (#171, V1.30) and #91 declared the
security architecture. Issue #92 asks for the authentication baseline:
identity model, credential contract, authenticated context, propagation,
events and a substitutable mechanism — without duplicating either.

## Decision
- `src/authentication/`: `Identity`, `AuthenticationContext`
  (principal_id, authenticated, auth_method, issued_at, expires_at),
  `CredentialPresentation` by **reference only**, and
  `AuthenticationService` with an injected verifier (dependency
  injection; the existing API-key check or a future IdP plugs in).
- Missing/invalid/expired/disabled credentials fail generically with
  401; the coarse category is audited, credential values never enter
  the service, events, store or reports.
- Identity propagates via `contextvars` (API -> application -> runtime).
- A declared-baseline platform gates completeness fail-closed: approved
  method, externalized configuration reference, expiry policy,
  protected endpoints (public only with justification) and the required
  capabilities. No declarations = "insufficient data".
- Stdlib only, provider-neutral, local cost 0.0. No route accepts
  credential values; enforcement stays in the existing API dependency.

## Consequences
Ready means the baseline is declared and approved — not that any
endpoint is proven protected at runtime. Wiring the service into the
request path and OpenAPI security scheme happen at integration.
