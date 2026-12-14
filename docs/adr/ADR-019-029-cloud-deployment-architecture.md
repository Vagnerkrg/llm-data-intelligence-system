# ADR-019-029 — Cloud & Deployment Architecture (provider-neutral)

Status: proposed (issue #119)

## Context
The system needs an official cloud/deployment architecture without a paid
provider budget. Decisions must be explicit, reviewable and reversible.

## Decision
Record architecture decisions in a declared registry
(`src/cloud_architecture/`): components, environments
(development/testing/staging/production), and one accepted decision per
strategy (container, image, registry, configuration, secrets, networking,
persistence, storage, model/artifact, resource, health/readiness/liveness,
CI/CD, deployment, rollback, observability, security, API/UI deployment
models, migration, backup, disaster recovery, scaling, provider
abstraction, boundaries and ownership). Accepted decisions require declared
trade-offs; provider-specific decisions require an abstraction note; naming a
paid provider without that declaration is rejected. Completeness is
fail-closed: missing strategies mean the architecture is not complete.

## Trade-offs
- Registry overhead vs. decisions scattered in prose.
- Provider-neutral now vs. managed-service convenience later (deferred until
  budget exists; abstraction note is the bridge).

## Consequences
Nothing is provisioned by this module. Cost stays 0.0 locally. Future
provider adoption supersedes decisions instead of rewriting history.
