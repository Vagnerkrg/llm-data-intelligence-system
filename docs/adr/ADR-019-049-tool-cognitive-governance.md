# ADR-019-049 — Tool & Cognitive Governance

Status: proposed (staging, issue #98)

## Decision
Governance is an explicit, versioned, independently approved policy
evaluated before tool execution, cognitive actions (learning, knowledge,
memory) and autonomous evolution. Deny-by-default, least privilege
(wildcard allow rejected), no implicit privileges for Agent Runtime,
Learning or Autonomous Evolution. Decisions are allow / deny /
require_approval with risk low/medium/high/critical, recorded with
execution_id, principal and correlation_id. High-risk operations
require approval; overrides only apply to require_approval, by a
second person with a reason — deny/forbidden can never be overridden.
ALLOW issues a single-use, expiring receipt that tool execution must
consume, preventing bypass. Parameter values never enter governance;
only names are checked and secret-like names are rejected. Governance
failures fail safely (deny). Stdlib only, provider-neutral, cost 0.0.

## Consequences
Runtime paths must call GovernanceService before acting (integration
step); until wired, the gate only proves a declared policy exists.
