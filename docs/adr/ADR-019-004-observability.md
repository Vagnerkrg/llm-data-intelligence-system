# ADR-019-004: Cloud Observability & Monitoring (V1.32, issue #159)

- **Status:** Accepted
- **Date:** 2026-12-05
- **Context:** Phase 20 — Cloud & Deployment (V1.32), issue #159
- **Related:** ADR-019-001 (secrets/config), ADR-019-002 (IaC), ADR-019-003 (CI/CD), V1.28 Observability

## Context

V1.28 built the observability core: structured logging (JSON lines),
execution traces with `execution_id` / `trace_id` / `correlation_id`,
a metrics collector, an event emitter and an agent-runtime
observability layer — all local, in-process, writing to SQLite and
JSONL files. V1.32 needs the cloud-facing layer on top of it:

- **Signals**: logs, metrics, traces and alerts in one place.
- **SLOs / SLIs**: latency, error rate and execution success with
  error budgets and burn rate.
- **Alerting**: 13 rules, dedup, suppression, correlation into
  incidents, runbooks.
- **Release monitoring**: deploy markers and before/after regression
  detection.
- **Cost monitoring**: what the monitoring itself costs, with a
  budget.
- **Retention & backup**: how long each signal lives, and how to
  restore it.
- **Dashboards**: 10 dashboards as code, exportable to Grafana.

The constraint from the product owner (2026-12-05): **no budget for
paid cloud**. Everything must run free and provider-neutral:
Docker/Compose locally, Prometheus as a container, no managed
services, no per-provider Terraform, no real provider prices.

## Decision

Build the observability layer as a **local-first platform facade**
(`src/observability/services/platform.py`) that composes the
existing V1.28 services and the new ones, and expose it through the
FastAPI app:

| Area | Implementation |
| --- | --- |
| Metrics exposition | `GET /metrics` — Prometheus text format, rendered from the platform samples (no `prometheus_client` registry state in the API path; each render is independent and deterministic) |
| Readiness | `GET /ready` — public, like `GET /health`; aggregates the dependency health checks |
| SLOs | `GET /api/v1/observability/slos` — SLO report with SLI, target, error budget and burn rate |
| Alerts | `GET /api/v1/observability/alerts` — firing alerts, incidents, suppressions; `POST .../suppress` and `POST .../acknowledge` |
| Dashboards | `GET /api/v1/observability/dashboards[/{key}]` — catalog as code; `?format=grafana` exports one dashboard as Grafana JSON |
| Cost | `GET /api/v1/observability/cost` — cost report with budget ratio |

**Design principles:**

1. **Reuse V1.28, don't replace it.** Traces, events, structured
   logging and the metrics collector stay where they are. The
   platform reads from them; it does not re-implement collection.
2. **Logs, metrics and traces stay local files.** JSONL logs and
   SQLite traces are the source of truth. A `LogShipper` forwards
   JSONL lines to a sink (file by default) with recursive secret
   redaction, reusing the redaction contract from ADR-019-001.
3. **Prometheus scrapes the API, nothing else.** The API exposes
   `/metrics`; a Prometheus container scrapes it every 15s
   (`docker/observability/prometheus.yml`). No pushgateway, no
   remote-write, no managed Prometheus.
4. **Costs are zero by default.** Every unit price defaults to
   0.0. A price only becomes real when the operator sets it
   explicitly — the platform never invents a provider bill.
5. **Dashboards as code.** Dashboards are Python data (`Dashboard`,
   `Panel`) with a Grafana JSON export. No Grafana instance is
   required to define them; the export is validated by tests.
6. **Retention is per signal.** Logs 30 days, metrics 90, traces
   30, alerts 90, audit 365 — configurable through
   `LLM_OBSERVABILITY_*` environment variables.
7. **Security follows V1.30.** Observability read endpoints accept
   the read-only key (observing never triggers executions);
   suppress/acknowledge require the execute scope. Every access
   emits one audit event on the `llm.observability_audit` logger
   with the key identity — never key material.

## Alternatives considered

- **Managed observability (Datadog, New Relic, Grafana Cloud,
  CloudWatch, Azure Monitor):** rejected — paid, provider-specific,
  and against the owner's no-budget decision. Revisited only when
  the product is ready and paid infra is approved.
- **OpenTelemetry collector + Jaeger/Tempo:** heavier than needed
  for a single-service platform today; the V1.28 trace model already
  carries `trace_id` / `correlation_id`. OTel export is a future
  step, not a blocker for this milestone.
- **Prometheus `client` global registry in the API:** rejected —
  a shared registry accumulates state across requests and tests and
  makes renders non-deterministic. The renderer builds a fresh
  `CollectorRegistry` per call.
- **Pushing metrics from the app:** rejected — pull (scrape) is
  the Prometheus default and keeps the app free of export
  scheduling.

## Consequences

- The API gains one public endpoint (`/ready`) and one
  authenticated namespace (`/api/v1/observability/*`).
- SLO reports, alerts and cost reports state their sample count:
  an empty platform reads as "no data", never as invented data.
- **Known boundary (documented, not hidden):** executions
  triggered through `POST /api/v1/ask` do not record into the
  platform yet. Wiring the execution path into the facade is the
  follow-up work; until then the platform is fed by explicit
  `record_execution` calls (tests, smoke tests, future wiring).
- The `GET /metrics` endpoint is rate-limited like any other
  authenticated endpoint: 60 requests/minute per key is far above
  a 15s scrape interval.
- Runbooks for all 13 alert rules live in
  `docs/observability/runbooks.md`.

## References

- Issue #159 — "📊 #159 — Implement Cloud Observability &
  Monitoring"
- `docs/observability/architecture.md`
- `docs/observability/runbooks.md`
- `docker/observability/prometheus.yml`
