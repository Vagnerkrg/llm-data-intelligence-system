# Audit Trail & Governance Events (#97)

Flow: Security/Governance Event → AuditEvent → Sanitization →
AuditTrailService → AuditRepository (append-only JSONL, hash-chained)
→ queries by execution_id / actor / resource / action / period.

Event types: authentication success/failure; authorization
allowed/denied; protected resource access; invalid access attempt;
execution started/completed/failed; tool/cognitive/evolution
allowed/denied; adaptation applied; configuration changed; privileged
and administrative operations; security policy decision; relevant
failure.

Principles: independent from operational logs and UI; structured and
correlatable (execution_id, correlation_id, principal, security
context); secrets never stored; sensitive data minimized; retention
declared (default 365 days); audit reads restricted (admin scope at
integration); audit failures safe and counted; compatible with
Observability, ExecutionTrace and Security Events.

Runbook: `python scripts/audit_trail_report.py` (exit 0 only when the
declared gate is ready; exit 2 = insufficient data/blocked). If the
hash chain breaks, treat the store as tampered: preserve the file,
investigate access, do not rewrite history.
