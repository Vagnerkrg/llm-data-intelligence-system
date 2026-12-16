# ADR-019-044 — Authorization & Access Control baseline (#93)

## Status
Proposed (staging; integration pending).

## Decision
Add `src/authorization/` with Permission/Role/Policy/Resource models, an
`AuthorizationContext` propagated via `contextvars`, and a deterministic
`AuthorizationService`: deny-by-default, explicit deny wins, least privilege
(no wildcard-equivalent role), owner-only resource policies, and an
authorization event (failures included) for every decision. Authentication
(#92) stays separate; the service consumes an authenticated principal and
never sees credential values. Policies are injected (dependency injection),
so they remain substitutable for future UI/tool/cognitive policies.

## Consequences
- Read/execute/admin permissions are explicit per protected family
  (execution, trace, memory, knowledge, learning, evolution).
- Access denied is a generic 403; policy internals do not leak.
- The declared-baseline gate is fail-closed: no policies means
  "insufficient data", and coverage of all six families plus independent
  approval is required before "ready".
- Runtime endpoints still need wiring through the service at integration;
  the gate alone does not prove enforcement.
