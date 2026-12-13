# ADR-019-008 — Recommendation-only autoscaling (#160)

## Decision
Autoscaling decisions are audited recommendations with guardrails
(cooldown, hysteresis, max step, rate limit, budget, freeze,
environment ceilings). The system never calls a cloud API and
never scales itself; applying a decision stays with the operator
or deployment pipeline.

## Why
No paid cloud budget; provider-neutral local-first operation;
safety over automation. Stale or missing metrics freeze scaling
instead of guessing.

## Consequences
- Compatible with rolling, blue/green and canary deploys.
- Real actuation, when a provider is chosen, consumes the audit
  events (reason, trigger, previous/new capacity) as its input.
- Costs stay 0.0 until prices are declared.
