# Observability Architecture — V1.32 (#159)

Cloud & Deployment milestone, provider-neutral and free-tier only
(ADR-019-004). This document describes how logs, metrics, traces,
alerts, SLOs, dashboards and costs fit together on top of the
V1.28 observability core.

## Layers

```
┌──────────────────────────────────────────────────────────────┐
│ API (FastAPI)                                                │
│  GET /metrics          GET /ready                            │
│  GET /api/v1/observability/{slos,alerts,dashboards,cost}     │
│  POST /api/v1/observability/alerts/{key}/{suppress,ack}      │
└───────────────────────────┬──────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────┐
│ ObservabilityPlatform (facade)                               │
│  record_execution · signals · slo_report · evaluate_alerts   │
│  cost_report · readiness · release monitoring · retention    │
│  backup / restore · log shipping                             │
└───┬───────┬───────┬───────┬───────┬───────┬───────┬─────────┘
    │       │       │       │       │       │       │
  SLOs  Alerting Health  Prometheus Dash-  Retention Cost
        (13     (deps)   exposition boards  & backup &
        rules)   & ready  (/metrics) (10)   audit
```

The platform composes the V1.28 services — structured logging,
execution traces, metrics collection, event emitter — and adds the
cloud-facing layer. It does not replace them.

## Signals

| Signal | Source | Storage | Retention (default) |
| --- | --- | --- | --- |
| Logs | `StructuredLogger` (JSON lines) | JSONL files | 30 days |
| Metrics | `MetricsCollector` + platform samples | Prometheus scrape of `/metrics` | 90 days |
| Traces | `ExecutionTraceService` | SQLite (`data/observability`) | 30 days |
| Alerts | `AlertManager` | in-process + audit log | 90 days |
| Audit | `llm.observability_audit` logger | JSONL files | 365 days |

Every trace carries `execution_id`, `trace_id` and
`correlation_id` (V1.28). Logs shipped by the `LogShipper` keep
those ids and are redacted recursively before leaving the process:
any key matching the secret contract (`api_key`, `token`,
`password`, `secret`, …) becomes `***`.

## SLOs and error budgets

Three SLOs, 30-day rolling windows:

| SLO | Indicator | Target |
| --- | --- | --- |
| Latency | share of executions under 2.000 ms (p95) | 95% |
| Error rate | share of executions without error | 99% |
| Execution success | share of successful executions | 99% |

The error budget is `(1 − target) × samples`. Consuming it faster
than the window allows is a burn rate above 1.0. The SLO report
states its sample count: with no executions the SLI is `null`,
never a fabricated number.

## Alerting

13 rules (see `runbooks.md` for the response procedure of each):

| Rule | Condition | Severity |
| --- | --- | --- |
| `high_error_rate` | error rate > 5% | Critical |
| `high_latency` | p95 latency > 2.000 ms | Warning |
| `service_down` | service unreachable | Critical |
| `dependency_failure` | any dependency down | Critical |
| `database_failure` | database down | Critical |
| `queue_failure` | queue down | Critical |
| `cache_failure` | cache down | Critical |
| `provider_failure` | provider (HF) down | Critical |
| `high_cpu` | CPU > 85% | Warning |
| `high_memory` | memory > 85% | Warning |
| `storage_exhaustion` | disk > 90% | Warning |
| `certificate_expiration` | certificate < 14 days | Warning |
| `security_alert` | > 10 denied auth events / window | Critical |

Alerts are deduplicated by fingerprint (`rule_key` + dependency),
carry their `correlation_id`, and can be suppressed (minutes) or
acknowledged (fingerprint). Alerts sharing a `correlation_id` or a
dependency correlate into one incident. Every rule has an owner
and a runbook.

## Dashboards

10 dashboards as code (`src/observability/services/dashboards.py`),
each with 2–4 panels:

Executive, Application, API, Cognitive, Infrastructure, Database,
Queue, Cache, Security, Cost.

`GET /api/v1/observability/dashboards/{key}?format=grafana` exports
one dashboard as Grafana JSON (title, uid `llm-<key>`, panels with
Prometheus targets). No Grafana instance is required to define or
export them.

## Prometheus

A Prometheus container scrapes the API (`docker/observability/
prometheus.yml`, every 15s, job `llm-api`, target `api:8000`).
The API renders `/metrics` from the platform samples on every
request — no shared registry, no push. The rate limit (60
requests/minute per key) is far above a 15s scrape interval.

Metrics exposed:

- `llm_executions_total{outcome="success|failure"}` — counter
- `llm_execution_duration_seconds` — histogram (buckets 0.1s–60s)
- `llm_process_cpu_percent`, `llm_process_memory_percent`,
  `llm_process_disk_percent` — gauges
- `llm_build_info{version="…"}` — info

## Release monitoring

A deploy is recorded as a `ReleaseMarker` (artifact tag =
commit SHA, environment, timestamp). `detect_regression` compares
the metric window before the deploy with the window after it:

- error rate up by more than 0.02 → regression;
- p95 latency up by more than 25% → regression;
- fewer than 10 samples in either window → inconclusive, never a
  false alarm.

A regression recommends rolling back to the previous artifact
(see `runbooks.md`, "Release regression").

## Cost monitoring

Every unit price defaults to **0.0**: the platform never invents
a provider bill. The operator sets a price per signal
(`record_cost(signal, units, unit_price=…)`) or a monthly budget
(`LLM_OBSERVABILITY_COST_BUDGET`). The cost report shows the
total, the per-signal breakdown, the budget ratio, and flags
`budget_warning` (≥ 80%) and `over_budget` (> 100%).

## Retention and backup

`RetentionEnforcer` deletes finished traces older than their
signal's retention and prunes JSONL log files by timestamp
(undated and malformed lines are kept, never silently dropped).
`export_traces` / `import_traces` move traces as JSONL (one line
per trace, idempotent — existing traces are skipped);
`backup_file` copies a store file with a SHA-256 checksum.

## Configuration

All settings through `LLM_OBSERVABILITY_*` environment variables
(see `src/observability/services/config.py`):

- `PROMETHEUS_SCRAPE_INTERVAL_SECONDS` (default 15)
- `LOG_LEVEL` (default `INFO`)
- `TRACES_RETENTION_DAYS` (30), `METRICS_RETENTION_DAYS` (90),
  `LOGS_RETENTION_DAYS` (30), `ALERTS_RETENTION_DAYS` (90),
  `AUDIT_RETENTION_DAYS` (365)
- `COST_BUDGET` (unset = no budget)
- `STORAGE_PATH` (default `data/observability`)
- `LATENCY_TARGET` (0.95), `ERROR_RATE_TARGET` (0.99),
  `SUCCESS_TARGET` (0.99)

## Security

- Read endpoints accept the **read-only** API key; observing the
  platform never triggers executions.
- `POST .../suppress` and `POST .../acknowledge` require the
  **execute** scope.
- `GET /ready` is public by design, like `GET /health`:
  orchestrators cannot present an API key.
- Every access to a dashboard, SLO, alert or cost report emits one
  audit event on `llm.observability_audit` with the key identity —
  never key material.
- Logs are redacted before shipping (see "Signals").

## Known boundary

Executions triggered through `POST /api/v1/ask` do **not** record
into the platform yet. Wiring the execution path into the facade
is follow-up work; until then the platform is fed by explicit
`record_execution` calls (tests, smoke tests, future wiring). The
reports always state their sample count, so an empty platform
reads as "no data", never as invented data.
