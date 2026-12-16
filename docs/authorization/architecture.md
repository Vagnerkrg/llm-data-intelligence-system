# Authorization & Access Control (#93)

Flow: Authenticated principal → `AuthorizationContext` → policy evaluation →
`AccessDecision` (ALLOW/DENY) → protected resource.

- Deny by default; explicit deny wins over allow and role permissions.
- Least privilege: permissions are explicit `family:action` pairs
  (read/execute/admin) for execution, trace, memory, knowledge, learning
  and evolution APIs; wildcard-equivalent roles are rejected.
- Resource-based access via `owner_only` policies.
- Every decision records an authorization event; failures are auditable.
- Compatible with #91 (security architecture) and #92 (authentication
  baseline): authentication proves who, authorization decides what.

## Runbook
- Report: `python scripts/authorization_report.py` (exit 0 only if ready,
  exit 2 with "insufficient data" when nothing is declared).
- Declare policies via `POST /api/v1/authorization/policies` (execute scope)
  with `declared_by`, an independent `approved_by` and `declared_at`.
- Never put credential values in policy payloads; secret-like fields are
  rejected and never stored.
