# IaC Governance architecture (issue #131)

Declared baseline over the existing provider-neutral IaC (#153), integrating
environment readiness (#125), deployment automation (#126) and security
hardening (#130) by reference — none of them is duplicated.

- **Modules**: one declared module per category (network, compute, containers,
  storage, database, iam, secrets_references, monitoring, deployment), with
  naming convention `^[a-z][a-z0-9-]{1,62}$`, owner, versioned `source_ref`,
  pinned `version` and mandatory tags (environment/service/owner).
- **Environments**: development, staging and production declare their modules,
  non-secret variables, outputs, opaque secret references, state management
  (storage, locking, backup, access control) and immutability. Strict
  environments (staging/production) require locking, backup and immutability.
- **Plan / diff**: every change declares its actions and the four validations
  (syntax, configuration, security, policy) as pass/fail. Production plans
  require approval from someone other than the requester; delete/replace in
  production additionally requires explicit destroy approval.
- **Drift**: observations per environment/resource; the latest observation
  wins and unresolved drift blocks readiness.
- **Reproducibility**: per-environment evidence from a clean environment with
  health checks passed, fresh within `LLM_IAC_EVIDENCE_MAX_AGE_DAYS` (90).
- **Gate**: fail-closed. Nothing declared = "insufficient data". Ready never
  proves the real infrastructure matches the declaration; nothing here
  provisions, applies or destroys.

API: `/api/v1/iac/*` (read on GET, execute on POST). CLI:
`scripts/iac_governance_report.py` (exit 0 only when ready, 2 otherwise).
