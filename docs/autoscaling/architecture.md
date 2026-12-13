# Autoscaling Architecture (V1.32 #160)

Provider-neutral, recommendation-only autoscaling. No cloud API is
called; decisions are audited recommendations the operator or the
deployment pipeline (rolling, blue/green, canary) may apply.

## Pools and signals
- **API pool** scales on CPU, memory and p95 latency vs target.
- **Worker pool** scales on queue depth per worker, then CPU/memory.
- Unmeasured metrics are `None`; with no signal the answer is
  "insufficient data" — numbers are never invented.

## Resource profiles & environment limits
Per-pool min/max/current via `LLM_AS_API_*` / `LLM_AS_WORKER_*`.
Environment ceilings cap the maximum: development/testing 2,
staging 4, production 8 instances per pool.

## Scaling policies
Hysteresis (scale-down thresholds strictly below scale-up),
cooldown (longer for scale-down), max step, decisions-per-hour
rate limit, budget protection and an operator freeze. Scale-down
follows the drain plan: stop new work → finish active work →
persist state → remove traffic → shutdown.

## Capacity planning & load testing
Complements #150 (capacity planning) and #151 (load testing):
declared limits here should come from those measurements, not
guesses. Costs default to 0.0 locally and only use declared prices.

## Failure scenarios
Instance, worker, autoscaler and network failure each have a
recovery plan (`GET /api/v1/autoscaling/recovery/{scenario}`):
freeze on stale metrics, keep current capacity, replace within
max capacity, validate health before returning traffic.

## Cost controls
Monthly budget + budget alert fraction block scale-up that would
project over budget. API/worker costs are reported separately.

## Troubleshooting
- `insufficient_data`: no measured signal was recorded.
- `blocked_by=cooldown|rate_limit|budget|freeze|instance_limit`:
  the guardrail that held the decision is named in the audit event.
- Reports state their sample count; empty reports say so.
