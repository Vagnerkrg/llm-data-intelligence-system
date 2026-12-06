# ADR-019-007 — Capacity Planning & Auto-Scaling Strategy

- Status: accepted (V1.32 #150)
- Context: #151 measures load, #158/#159 add cache/queue and
  observability. Capacity decisions still had no formal model:
  minimum/maximum capacity, headroom, cooldown and cost/SLO
  guardrails were implicit.

## Decision

Add `src/capacity/` (stdlib only, provider-neutral, local/free):

- **Declared numbers only.** Per-instance throughput and provider
  quotas have no defaults; without them the planner answers
  "insufficient data". Cost per instance-hour and monthly budget
  default to 0.0 (local setup); cost is computed only from
  operator-declared values.
- **Explicit limits.** `LLM_CAP_MIN_INSTANCES` /
  `LLM_CAP_MAX_INSTANCES` bound every decision.
- **Hysteresis + cooldown + rate limit + max step** make scaling
  predictable and loop-free; direction flips inside the cooldown
  are blocked.
- **Guardrails before action:** cost protection (declared budget),
  SLO protection (no scale-in during a p95 latency breach) and an
  operator security freeze.
- **Decisions are recommendations.** No cloud API is called; an
  operator or a future adapter applies them. This keeps the
  no-paid-services rule of the V1.32 track.
- Signals: request, resource (CPU/memory), queue, cognitive
  workload (agents/long-running tasks) and provider quota pressure.
  Unmeasured signals are `None`, never zero.
- Reports: daily/weekly/monthly windows, demand forecast
  (least-squares + moving average, minimum 3 points) and scaling
  efficiency. Empty windows report "insufficient data".

## Consequences

- API: `GET /api/v1/capacity/dashboard|config|reports/{name}`
  (read-only key), `POST /api/v1/capacity/samples|analyze`
  (execute scope), rate-limited, canonical error envelope.
- Config lives in the package (`LLM_CAP_*`), not `RuntimeConfig`,
  to avoid conflicts with unmerged V1.32 branches; names stay stable
  if it moves later.
- Follow-ups: feed real telemetry from #159 observability and the
  #158 queue; provider failover/load-balancing belong to #156/#160;
  measured per-instance throughput can come from #151 load runs.
