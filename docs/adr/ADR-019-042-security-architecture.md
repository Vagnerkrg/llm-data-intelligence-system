# ADR-019-042 — Security & Governance Architecture baseline (issue #91)

## Decision
Record the Security & Governance architecture as a declared, reviewed
baseline: 10 boundaries, 7 relations, 16 principles and 15 policies.
Boundaries must declare an enforcement point, `default_decision=deny`
and `failure_mode=fail_secure`. Approval requires a second person and a
fresh review (default 180 days). Empty input is "insufficient data".

## Context
V1.30 needs the architecture defined before enforcement work. Existing
runtime controls (API key scopes, audit logging, rate limiting) are not
re-implemented here; compliance (#139), posture (#148) and hardening
(#130) stagings cover their own scopes.

## Consequences
"Ready" means completely declared and reviewed — never proof the running
system is secure. Stdlib only, provider-neutral, cost 0.0, no secret
values accepted or stored.
