# ADR-019-048 — Audit Trail & Governance Events (#97)

## Context
Security/governance actions need structured traceability independent of
operational logging, without storing sensitive data (#92/#93/#96, V1.28).

## Decision
- `src/audit_trail/`: typed `AuditEvent` (type/actor/resource/action/
  outcome/severity/context/metadata), `AuditTrailService`,
  append-only JSONL `AuditRepository`.
- Sanitization: secret-looking metadata fields dropped by name,
  secret-looking values redacted; security context sanitized too.
- Tamper-evidence: SHA-256 hash chain over previous hash + canonical
  payload; `verify_chain()` detects alteration/removal/reordering.
  Detection, not prevention against a writer with file access.
- Queries by execution_id, actor, resource, action, type and period.
- Safe failure: recording never raises into the caller by default;
  failures are counted in summary, never silent.
- Declared baseline gate (retention, admin read access + owner,
  capabilities, independent approval, freshness, valid chain),
  fail-closed; empty = "insufficient data".
- API `/api/v1/audit-trail/*`, CLI `scripts/audit_trail_report.py`.
  Stdlib only, provider-neutral, local cost 0.0.

## Consequences
Runtime wiring (auth/authorization/execution/tool/cognitive/evolution
events, Observability/ExecutionTrace/Security Events integration,
admin-scope reads) happens at integration; until then ready means the
declared baseline was reviewed, not that every action is audited.
