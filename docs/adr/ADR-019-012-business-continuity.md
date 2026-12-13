# ADR-019-012 — Business Continuity (V1.32 #161)

Status: proposed (staging, awaiting integration)

## Context

Disaster recovery (#152, `src/dr`) covers the technical layer:
backup, verify, restore, drills. It does not cover the organisational
layer of an incident: which functions matter most, what depends on
what, when to activate the continuity plan, who does what, how to
communicate, and how to return to normal operation.

## Decision

Add `src/bc`, a local/provider-neutral, stdlib-only package:

- **BIA** (`bia.py`): ranks critical functions from operator-declared
  inputs only; undeclared impact is "insufficient data".
- **Dependencies** (`dependencies.py`): maps critical dependencies,
  flags single points of failure, answers "what breaks if X fails".
- **Activation** (`activation.py`): declared criteria (severity +
  downtime threshold), role assignments with gaps reported, and a
  return-to-operation checklist that never auto-completes.
- **Communication** (`comms.py`): per-audience drafts formatting
  operator-supplied facts; unknown facts render as
  "under investigation"; every draft requires human approval and
  nothing is sent by the system.
- **Store/platform/reports**: append-only JSONL events, facade,
  dashboard/metrics/plan reports, API `/api/v1/bc/*`, CLI
  `scripts/bc_report.py`.

## Consequences

- Zero cost, no paid cloud, no new services.
- No invented numbers: thresholds, costs and tolerances exist only
  when declared via `LLM_BC_*` or request payloads.
- DR stays the single source for backup/restore; BC references it
  (return checklist includes the DR verify step).
- Follow-ups: feed real downtime from observability (#159) into
  activation evaluation; wire approved drafts to a chosen channel
  only with explicit operator decision.
