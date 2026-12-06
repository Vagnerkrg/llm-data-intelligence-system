# Capacity Planning Architecture (V1.32 #150)

```
Telemetry sample ──► Forecast ──► Planner ──► Scaling controller ──► Decision
(cpu, memory,        (demand      (required    (hysteresis,          (scale_out /
 requests, queue,     trend,       instances,   cooldown, rate        scale_in /
 agents, provider,    unexpected   headroom,    limit, cost/SLO/      hold / blocked)
 db, storage,         growth)      cost)        security guardrails)
 network)
        └────────────► Alerts (warning/high/critical/saturation/…)
        └────────────► Reports (daily/weekly/monthly/forecast/efficiency)
```

Modules in `src/capacity/`: `config` (LLM_CAP_* limits/budgets),
`telemetry` (samples; unmeasured = None), `forecast`, `planner`,
`scaling`, `alerts`, `reports`, `store` (JSONL), `platform` facade.

Principles: capacity is measurable and bounded; production keeps
headroom; scaling is predictable, controlled and loop-free; cost
and SLO guardrails run before any change; nothing is invented —
missing measurements produce "insufficient data".
