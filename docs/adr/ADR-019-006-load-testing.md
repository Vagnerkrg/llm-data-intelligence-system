# ADR-019-006: Cloud Performance Optimization & Load Testing (V1.32, issue #151)

- **Status:** Accepted
- **Date:** 2026-12-06
- **Context:** Phase 20 — Cloud & Deployment (V1.32), issue #151
- **Related:** ADR-019-001 (secrets/config), ADR-019-004 (observability), ADR-019-005 (cache/queue/async processing), V1.28 Observability, V1.30 Security & Governance

## Context

Issue #151 asks for a formal Performance Engineering strategy:
measure, test, diagnose and optimize the platform under different
load levels — application, API, Agent Runtime, Cognitive Pipeline,
database, storage, network, containers and AI providers — without
compromising SLOs, security, reliability or cognitive quality.

The constraint from the product owner (2026-12-05): **no budget for
paid cloud**. Everything must run free and provider-neutral: local
containers, in-process load generation, no managed load-testing
service, no per-provider pricing. The same rule already governs
#159 (observability) and #158 (cache/queue).

## Decision

Build the performance layer as a **local-first platform facade**
(`src/performance/platform.py`) that composes small, single-purpose
services, and expose it through the FastAPI app:

| Area | Implementation |
| --- | --- |
| Load generation | `src/performance/harness.py` — `LoadRunner` runs a scenario against a callable target or a localhost HTTP URL; one sample per request (latency, status, stage split, error) |
| Metrics | `src/performance/metrics.py` — nearest-rank percentiles (P50/P75/P95/P99), throughput, error rate, per-stage latency, process CPU/memory (stdlib only) |
| Scenarios | `src/performance/scenarios.py` — presets `normal`, `peak`, `stress`, `spike`, `endurance`, `gate`; kinds `load`, `stress`, `spike`, `endurance`, `regression`, `gate`, `provider`, `cognitive` |
| Baselines | `src/performance/baselines.py` — one JSON file per scenario; explicit promotion; comparison reports p95/throughput/error deltas and flags regressions |
| Gates | `src/performance/gates.py` — PASS/WARNING/FAIL per check (latency, throughput, error, resource, SLO); a run with no successful samples cannot pass |
| Alerts | `src/performance/alerts.py` — the six rules of the issue (latency, throughput, resource saturation, performance regression, provider latency, database latency), fingerprint dedup + cooldown, suppress/acknowledge |
| Bottlenecks | `src/performance/bottlenecks.py` — evidence-based classification (cpu, memory, database, network, provider, queue, storage, application fallback) |
| Profiling | `src/performance/profiling.py` — `StageProfiler` (context manager + decorator) with per-stage p50/p95/share |
| Reports | `src/performance/reports.py` — daily, weekly, monthly, load-test, stress-test, performance-regression, optimization; `insufficient_data` when empty |
| Correlation | `src/performance/correlation.py` — load + declared capacity + latency + cost + error rate; saturation estimate only from two measured points |
| Optimization | `src/performance/optimization.py` — Improve/Neutral/Regress/Reject from before/after runs |
| Dashboard | `src/performance/dashboard.py` — the dashboard payload of the issue (percentiles, throughput, errors, resources, stage latencies, bottlenecks, regressions) |
| Persistence | `src/performance/store.py` — runs as JSONL, atomic writes, corrupt lines skipped, retention pruning |
| API | `src/api/routes_performance.py` — `GET /api/v1/performance/*` (health, scenarios, dashboard, runs, reports, alerts, baselines) and `POST` (run, promote baseline, suppress/acknowledge, evaluate optimization, correlate) |
| CLI | `scripts/run_load_test.py` — `python scripts/run_load_test.py --scenario stress --url http://localhost:8000/health --gate` |

**Design principles:**

1. **Measure, never invent.** A run with no samples reports zeros
   and cannot pass a gate; a report with no runs says
   `insufficient_data`; a saturation estimate needs two measured
   points. The platform never reports a latency it did not measure.
2. **Stdlib only.** No new dependency: percentiles, threading,
   `urllib`, `resource` and `time` cover the harness. The load
   generator runs in-process, so a load test works on a laptop, in
   CI, or against a local container with nothing to install.
3. **Budgets are defaults, not measurements.** p95 2000 ms (the
   same threshold as the #159 SLOs, so the gate and the SLOs cannot
   disagree), p99 5000 ms, error rate 1%, throughput floor 1 req/s,
   CPU/memory ceilings 90%. All configurable through `LLM_PERF_*`
   (see `.env.example`).
4. **Caps keep a run bounded.** At most 200 virtual users and 600 s
   per run unless explicitly raised. A scenario that exceeds a cap
   is rejected, never silently trimmed.
5. **The API never fetches an arbitrary URL.** It only runs the
   in-process `noop` target; HTTP targets are restricted to
   localhost and belong to the CLI script. An API that fetches URLs
   is an SSRF hole.
6. **Configuration lives in this package, not in `RuntimeConfig`.**
   The #158 cache/queue extension of `RuntimeConfig` is still
   unmerged and would conflict; the performance variables
   (`LLM_PERF_*`) are parsed by `src/performance/config.py` with
   the same fail-closed style as ADR-019-001. When #158 merges,
   they may move into `RuntimeConfig`; names and defaults stay.
7. **Costs are zero by default.** Every cost defaults to 0.0. A
   price only becomes real when the operator sets it explicitly —
   the platform never invents a provider bill (the #158/#159
   convention).
8. **Reads use the read-only key; state changes need execute
   scope.** Running a scenario, promoting a baseline, suppressing
   or acknowledging an alert and evaluating an optimization all
   require the full key (V1.30 #174).

## What this does NOT do (follow-ups)

- **Executions via `POST /api/v1/ask` do not record into this
  facade yet** — wiring the execution path into the platform is
  follow-up work (the same boundary #159 documents for its
  facade). The platform accumulates what is recorded through
  `run_scenario`/`record_external_run` and what the CLI stores.
- **Capacity inputs are declared, not measured.** #150 (capacity
  planning) owns measured capacity; until it exists, correlation
  labels its inputs as declared.
- **No integration with the #159 alert manager yet.** The six
  performance rules are standalone (same pattern as the #158
  rules); converging them into one alerting surface belongs to
  #164 (integration).
- **Provider/database latency budgets are fixed** (1000 ms /
  500 ms) in this issue; making them configurable is a small
  follow-up once real provider baselines exist.
- **The harness measures the process, not the machine.** CPU% is
  the process CPU time over wall time; machine-level saturation
  (container limits, host CPU) belongs to #160 (autoscaling) and
  the container metrics of #159.
- **README dashboard numbers will be re-synced after the #188 /
  #189 merges.** This PR is based on main (Cloud 10%, 1341
  tests); it moves Cloud to 15% and the validation count to its
  own measured total. The #188 (25% / 1548) and #189 (20% / 1512)
  numbers were each computed from the same base and will be
  reconciled when the branches land.
