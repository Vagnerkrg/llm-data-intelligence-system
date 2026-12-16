# Tool & Cognitive Governance (issue #98)

Flows: Tool Request → Authentication Context (#92) → Authorization
(#93) → Governance Policy Evaluation → Risk Assessment
(ALLOW / DENY / REQUIRE APPROVAL) → Tool Execution (consumes the
single-use ALLOW receipt) → Observability → Audit Trail (#97).
Cognitive and evolution actions follow the same decision shape;
autonomous evolution requires approval unless a policy explicitly
allows it, and forbidden operations can never be overridden.

Components: `GovernanceService`, `GovernanceContext`,
`GovernancePolicy` (versioned), `GovernanceRule`, `GovernanceDecision`,
`ToolPolicy` (risk class, allowed/forbidden parameters, execution and
frequency limits), `CognitivePolicy` (learning/knowledge/memory/
cognitive), `EvolutionPolicy`, `ResourcePermission`,
`ActionPermission`, `RiskLevel`. Decisions, denied actions, high-risk
actions and policy violations are recorded in an append-only JSONL
store (receipts never persisted). Declared-baseline gate is
fail-closed: no policy = "insufficient data".

Runbook: `python scripts/governance_report.py` (exit 0 only if ready,
2 otherwise). API: `/api/v1/governance/*` (read on GET, execute on
POST). Config: `LLM_GOVERNANCE_STORE`, `LLM_GOVERNANCE_MAX_AGE_DAYS`,
`LLM_GOVERNANCE_RECEIPT_TTL_SECONDS`.
