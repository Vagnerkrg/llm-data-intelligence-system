# ADR-019-028 — Cost optimization cycle with declared savings only

Status: accepted (issue #149)

## Context
#162 owns FinOps prices/budgets/forecasts; #142 owns resource quotas.
#149 still needs the optimization loop itself without duplicating either.

## Decision
`src/cost_optimization` records the cycle only: declared opportunity ->
impact analysis (SLO/security/reliability/quality) -> independent approval
-> recorded implementation (executed by humans elsewhere) -> post-change
verification. Realized saving is computed solely as declared baseline minus
declared measured cost with matching currency and period; otherwise the
result is "insufficient data". Guardrail failure recommends rollback.
Exceptions need owner, justification, independent approver and expiration.
Reviews are recorded per cadence. Stdlib only, provider-neutral, cost 0.0,
no price is ever invented and no change is executed by this module.

## Consequences
Savings claims become auditable; undeclared data blocks approval/verification
instead of producing optimistic numbers.
