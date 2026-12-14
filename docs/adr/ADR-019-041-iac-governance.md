# ADR-019-041 — IaC governance as a declared baseline (issue #131)

## Decision
Govern Infrastructure as Code through a declared baseline (`src/iac_governance`):
modules per category, environments, variables/outputs, secret *references*,
plan/diff review, destroy control, state management, drift observations and
reproducibility evidence. The module never provisions, applies or destroys.

## Context
Provider-neutral IaC already exists (#153: Dockerfile, Compose, k8s manifests);
environment readiness is #125, deployment automation is #126 and security
hardening is #130. Issue #131 asks for declarative, versioned, reproducible,
auditable infrastructure with plan/approval/apply flow and protected state.
Without a chosen paid cloud provider, the honest increment is governance of
the declared baseline with a fail-closed gate.

## Consequences
- Undeclared categories/environments/state/evidence block readiness
  ("insufficient data" when nothing is declared).
- Production plans need independent approval; destroy/replace additionally
  needs explicit destroy approval.
- Secrets appear only as opaque references; secret-like fields are rejected.
- Stdlib only, provider-neutral, local cost 0.0.
