# Capacity Operations (V1.32 #150)

## Configure

Set `LLM_CAP_MIN_INSTANCES`, `LLM_CAP_MAX_INSTANCES` and, once a
load run (#151) has measured it, `LLM_CAP_REQUESTS_PER_MINUTE_PER_INSTANCE`.
Without the last one the planner honestly reports insufficient data.
Costs stay 0.0 locally; declare `LLM_CAP_COST_PER_INSTANCE_HOUR` and
`LLM_CAP_MONTHLY_BUDGET` only for a paid deployment.

## Use

- `POST /api/v1/capacity/samples` — record one telemetry sample.
- `POST /api/v1/capacity/analyze` — forecast + plan + decision + alerts.
  Pass `{"freeze": true}` to block scaling during an incident.
- `GET /api/v1/capacity/dashboard` — current state and alerts.
- `GET /api/v1/capacity/reports/{daily|weekly|monthly|forecast|efficiency}`
- CLI: `python scripts/capacity_report.py weekly`

## Runbook

- `capacity_warning`: watch headroom; check the forecast report.
- `capacity_high`/`capacity_critical`: expect a scale-out decision;
  if blocked, read the decision reasons (cooldown, budget, freeze).
- `capacity_saturation` / `maximum_capacity_reached`: demand meets
  the explicit maximum — raising it is an operator decision with
  cost impact, never automatic.
- `unexpected_growth`: demand doubled vs baseline; verify it is
  legitimate traffic before raising limits.
- `scaling_failure`: a decision could not be applied by the
  operator/adapter; capacity stays where it was.
