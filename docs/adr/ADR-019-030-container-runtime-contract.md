# ADR-019-030 — Container runtime contract validation (#120)

## Context
The repo already ships a multi-stage Dockerfile (non-root `appuser` uid
10001, stdlib HEALTHCHECK on `/health`, exec-form entrypoint with a
fail-closed config gate) and a compose file with healthcheck and restart
policy. What was missing is an explicit, testable contract for the runtime:
resource limits, read-only filesystem, dropped capabilities,
no-new-privileges, signal/grace handling and `.dockerignore` were neither
declared nor validated, so hardening could silently regress.

## Decision
Add `src/container_runtime/`: validation of a *declared* contract
(user, healthcheck, resources, signals, filesystem, security options,
image) plus static analysis of Dockerfile/compose text supplied by the
caller. Stdlib only, provider-neutral, cost 0.0, no Docker daemon access,
no image builds, no invented measurements — missing declarations yield
"insufficient data" and the gate fails closed. Secret-like fields are
rejected and never stored. Existing Dockerfile/compose are not modified by
this change; the hardening snippet in docs/container-runtime/ is a proposal
to apply deliberately during integration.

## Consequences
Runtime hardening becomes reviewable and testable in CI without a daemon.
Applying the compose snippet (limits, read_only+tmpfs, cap_drop,
no-new-privileges, stop_grace_period) and adding `.dockerignore` remain
explicit integration steps, validated by the existing deploy pipeline.
