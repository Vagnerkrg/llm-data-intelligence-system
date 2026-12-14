# ADR-019-035 — Deployment environment readiness (issue #125)

## Context
Existing provider-neutral IaC (Dockerfile, Compose, k8s manifests from #153)
runs the system, but per-environment infrastructure shape was not declared or
validated in one place. #144 covers configuration parity/drift; it does not
cover network/API/UI/persistence/storage/observability readiness.

## Decision
`src/deployment_env` validates declared environment specs (development,
testing, staging, production) against that IaC shape: immutable image digest
and TLS, backup, secret references and rollback required in strict
environments; probes, restart policy, replicas and resource requests/limits
per service; private/segmented network isolation; persistent volumes with
lifecycle; logging/metrics declared. Secret values are rejected; only opaque
references are accepted. Undeclared environments report "insufficient data".

## Consequences
Readiness is declared, never measured or provisioned. No cloud provider is
contacted and cost is 0.0. Real provisioning remains a deliberate operator
action using the existing IaC.
