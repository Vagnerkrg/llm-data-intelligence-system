# Cost Optimization Cycle (issue #149)

Cycle: identified -> analyzed -> approved/rejected -> implemented ->
verifying -> verified/rolled_back -> closed.

Rules:
- Baseline and estimated saving are declared money (amount, currency,
  period, source, declared_by); estimate cannot exceed baseline.
- Approval requires no analysis gaps and an approver different from owner.
- Implementation is recorded, never executed by this system.
- Verification needs declared measured cost and declared guardrail results
  (slo/security/reliability/quality). Realized saving exists only when
  baseline and measurement share currency and period.
- Exceptions expire (max 90 days by default) and need independent approval.
- Reviews: daily monitoring, weekly, monthly FinOps, quarterly optimization.

API: `/api/v1/cost-optimization/*` (read scope for dashboard, execute scope
for mutations). CLI: `scripts/cost_optimization_report.py`.
Local cost is 0.0; no provider price is assumed anywhere.
