# ADR-019-031 — Secrets reference inventory & rotation planning (#121)

## Context
#155 delivered runtime configuration validation (fail-closed, placeholder
detection, redaction) and #144 delivered multi-environment parity/drift
over declared snapshots. Neither tracks the *lifecycle* of the secrets
themselves: what references exist, who owns them, when they expire and
when rotation is due.

## Decision
Add `src/secrets_management/`: a declared inventory of secret
**references** (opaque pointers such as
`secret-store://llm/production/api-key`), never values.

- Payloads carrying value-like fields (`secret_value`, `password`,
  `token`, ...) or value-looking references (known credential prefixes,
  `NAME=value`) are rejected before anything is stored.
- Lifecycle is computed only from declared dates: issued/last-rotated +
  declared rotation interval, and declared expiry. No schedule declared
  means "insufficient data", never an invented deadline.
- Isolation: the same reference in two environments is a violation
  (production secrets are never development secrets).
- Strict environments (staging/production) using `env_file` are flagged;
  critical secrets have a rotation-interval ceiling.
- Rotation is a recommendation-only checklist with human approval in
  strict environments. Nothing here reads, creates, rotates or revokes a
  real secret; the provider stays replaceable (provider-neutral).
- Expected-reference declarations make missing secrets blocking instead
  of silently absent.

## Consequences
Stdlib only, local cost 0.0, no provider SDK, no secret value ever
enters the system, logs or the audit store. Wiring (router +
dependency + env knobs) is integration-pending; see
INTEGRACAO-PENDENTE.md in the staging area.
