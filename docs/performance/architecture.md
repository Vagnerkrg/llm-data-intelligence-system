# Performance Engineering & Load Testing — Architecture

V1.32 — Cloud & Deployment (ADR-019-006, issue #151).

## Purpose

A formal Performance Engineering capability for the LLM Data
Intelligence System: measure, test, diagnose and optimize the
platform under different load levels — application, API, Agent
Runtime, Cognitive Pipeline, database, storage, network,
containers and AI providers — without compromising SLOs,
security, reliability or cognitive quality.

## Architecture

```text
Scenarios (normal / peak / stress / spike / endurance / gate)
        │
        ▼
LoadRunner ──► Target (callable | localhost HTTP)
        │            │
        │            ▼
        │      Samples (latency, status, stage split, error)
        ▼
Metrics (P50/P75/P95/P99, throughput, error rate, resources)
        │
        ├─► Gates (PASS / WARNING / FAIL) ──► deployment gate
        ├─► Baselines (compare, regression detection)
        ├─► Alerts (6 declarative rules)
        ├─► Bottlenecks (evidence-based classification)
        ├─► Dashboard (issue payload)
        ├─► Reports (daily/weekly/monthly/load/stress/regression/optimization)
        └─► Correlation (load + declared capacity + latency + cost + errors)
```

## Components

| Module | Responsibility |
| --- | --- |
| `src/performance/config.py` | `LLM_PERF_*` variables, defaults, fail-closed validation |
| `src/performance/metrics.py` | Samples, nearest-rank percentiles, throughput, error rate, resource snapshots (stdlib) |
| `src/performance/scenarios.py` | Scenario model + built-in presets, validated against caps |
| `src/performance/harness.py` | `LoadRunner` (thread pool per virtual user), `TargetResult`, HTTP target, `LoadRun` serialization |
| `src/performance/profiling.py` | `StageProfiler` (context manager + decorator), per-stage aggregates |
| `src/performance/baselines.py` | JSON-file baselines, explicit promotion, regression comparison |
| `src/performance/gates.py` | PASS/WARNING/FAIL per check; SLO validation (95% < 2000 ms) |
| `src/performance/alerts.py` | Six declarative rules, fingerprint dedup + cooldown, suppress/acknowledge |
| `src/performance/bottlenecks.py` | Evidence-based classification (cpu/memory/database/network/provider/queue/storage/application) |
| `src/performance/reports.py` | The seven reports; `insufficient_data` when empty |
| `src/performance/correlation.py` | Load + declared capacity + latency + cost + errors |
| `src/performance/optimization.py` | Improve/Neutral/Regress/Reject from before/after runs |
| `src/performance/dashboard.py` | Dashboard payload of the issue |
| `src/performance/store.py` | Runs as JSONL (atomic writes, corrupt lines skipped, retention) |
| `src/performance/platform.py` | Facade: runs, gates, baselines, alerts, reports, audit log |
| `src/api/routes_performance.py` | `GET/POST /api/v1/performance/*` |
| `scripts/run_load_test.py` | CLI: scenarios, localhost HTTP targets, `--gate`, `--promote-baseline` |

## Performance Engineering Loop

```text
Measure → Baseline → Load Test → Identify Bottleneck → Optimize
   ▲                                                    │
   └──────── Compare ── Validate SLO ── Deploy ── Monitor
```

1. **Measure** — run a scenario; every request becomes a sample.
2. **Baseline** — promote a healthy run as the reference.
3. **Load Test** — run the same scenario again under the same shape.
4. **Identify Bottleneck** — the detector names the kind with evidence.
5. **Optimize** — change one thing, then evaluate before/after.
6. **Compare** — the baseline comparison and the optimization
   decision say whether the change helped, hurt, or did nothing.
7. **Validate SLO** — the gate must be PASS (or WARNING with a
   reason) before a deploy.
8. **Deploy & Monitor** — the gate protects the deploy; the
   dashboard and reports track the platform afterwards.

## Performance Test Model

| Kind | Shape | Purpose |
| --- | --- | --- |
| `load` | sustained expected load | does the platform hold the expected level? |
| `stress` | past the expected peak | where is the breaking point? |
| `spike` | sudden jump and back | does a burst recover cleanly? |
| `endurance` | moderate load, long time | leaks and slow degradation |
| `regression` | same shape as a baseline run | did this change regress anything? |
| `gate` | short run | deployment gate |
| `provider` | load on an AI provider target | provider latency under load |
| `cognitive` | load on the cognitive pipeline | cognitive latency under load |

## Budgets (defaults)

| Check | Budget | WARNING at |
| --- | --- | --- |
| p95 latency | 2000 ms | 1600 ms (80%) |
| p99 latency | 5000 ms | 4000 ms (80%) |
| Error rate | 1% | 0.8% (80%) |
| Throughput | floor 1 req/s | — (below floor = FAIL) |
| CPU | 90% | 72% (80%) |
| Memory | 90% | 72% (80%) |
| SLO | 95% under 2000 ms | 90% (5 points below target) |

A run with no successful samples cannot pass a gate. A check
whose signal was not recorded is WARNING ("not validated"), never
a silent PASS.

## Data

- Runs: `data/performance/runs.jsonl` (one JSON object per line).
- Baselines: `data/performance/baselines/<scenario>.json`.
- Retention: 90 days (configurable, `LLM_PERF_RETENTION_DAYS`).
- Everything is local files; no database, no cloud service.

## Security

- Reads accept the read-only API key; running a scenario,
  promoting a baseline, suppressing/acknowledging an alert and
  evaluating an optimization require the execute scope.
- The API only runs the in-process `noop` target. HTTP targets
  are localhost-only and belong to the CLI script.
- No secret is ever recorded in a sample, a report or an alert:
  errors carry only the exception type and a short message.
