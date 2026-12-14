# High availability runbook (#132)

## What this is
A local, provider-neutral model (`src/ha/`) answering three
questions: are we redundant, are we healthy, and what is the planned
failover? It never provisions infrastructure or executes a failover.

## Declaring topology
Set `LLM_HA_SERVICES` to JSON, e.g.
`[{"name":"api","replicas":[{"id":"api-1","zone":"zone-a","healthy":true},{"id":"api-2","zone":"zone-b","healthy":true}]}]`.
Optional: `LLM_HA_MIN_REPLICAS` (2), `LLM_HA_MIN_ZONES` (2),
`LLM_HA_AVAILABILITY_TARGET` (e.g. 0.999), `LLM_HA_DATA_DIR`.

## Reading the result
- `redundant`: survives one replica and one whole zone loss.
- `at risk`: findings list exactly what is missing.
- `insufficient data`: nothing declared; no number is invented.

## Failover
`POST /api/v1/ha/failover-plan` returns an ordered checklist with
survivors named. A human approves and executes it; the system only
plans. After any failover, restore redundancy before calling it done.

## Degradation
Healthy ratio 1.0 = normal; >= 0.5 = degraded (shed background work
first); below that = critical; zero healthy = down.
