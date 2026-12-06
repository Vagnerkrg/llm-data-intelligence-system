# Performance Engineering — Operations & Runbooks

V1.32 — Cloud & Deployment (ADR-019-006, issue #151).

## Running a load test

```bash
# Gate scenario (short, safe default)
python scripts/run_load_test.py --scenario gate

# Stress against the local API (server must be running)
python scripts/run_load_test.py --scenario stress \
  --url http://localhost:8000/health

# Deterministic run for CI (exact iteration count, no timing)
python scripts/run_load_test.py --scenario gate --iterations 50

# Fail the command when the gate is FAIL (deployment gates)
python scripts/run_load_test.py --scenario gate --gate

# Promote the run to the scenario baseline
python scripts/run_load_test.py --scenario peak --promote-baseline

# Save the full run (with every sample) as JSON
python scripts/run_load_test.py --scenario peak --output /tmp/run.json
```

## API

```bash
# Dashboard (read-only key is enough)
curl -H "X-API-Key: $LLM_API_KEY_READONLY" \
  localhost:8000/api/v1/performance/dashboard

# Run the gate scenario (full key required)
curl -X POST -H "X-API-Key: $LLM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"scenario": "gate", "max_iterations": 20}' \
  localhost:8000/api/v1/performance/runs

# One report
curl -H "X-API-Key: $LLM_API_KEY_READONLY" \
  localhost:8000/api/v1/performance/reports/load-test
```

## Configuration

All variables are optional; see `.env.example` (`LLM_PERF_*`).
An invalid configuration stops the CLI before any run starts.

## Runbooks

### Latency Alert

p95 latency above the 2000 ms budget.

1. Open the dashboard: which stage owns the time?
   `database` → see Database Latency Alert. `provider` → see
   Provider Latency Alert. No dominant stage → the application
   itself: profile the hot path with `StageProfiler`.
2. Compare with the baseline (`GET .../runs/{id}`): is this a
   regression or a new normal? A regression names the change to
   revert or fix.
3. If the load grew past the declared capacity, the answer is
   capacity (#150), not code.

### Throughput Alert

Throughput below the 1 req/s floor.

1. Check the error rate in the same run: a throughput collapse
   with errors is a failure, not a slowdown — read the error
   texts in the run samples.
2. Check the resource snapshot: CPU at the ceiling means the
   machine is saturated (see Resource Saturation Alert).
3. Check the queue depth (when provided): a deep queue means
   backpressure (#158), not a slow target.

### Resource Saturation Alert

CPU or memory above the 90% ceiling.

1. CPU: profile the run — a hot stage (usually `provider` or
   `cognitive_pipeline`) means the work itself is heavy; no hot
   stage with high CPU means contention (too many virtual users
   for the machine — lower the scenario or raise the machine).
2. Memory: check whether memory grows across endurance runs
   (a leak) or is flat (a working set that needs more RAM).
3. Never raise the ceiling to silence the alert: fix the load
   or the code, then re-run and compare with the baseline.

### Performance Regression Alert

p95 up 25%+ or error rate up 2+ points against the baseline.

1. Read the comparison reasons in the run detail — they name
   the exact delta.
2. Evaluate the change as an optimization (`POST
   .../optimizations/evaluate`): Regress/Reject means revert.
3. If the baseline is stale (the platform changed on purpose),
   promote a new baseline explicitly — never silently.

### Provider Latency Alert

Provider stage p95 above 1000 ms.

1. The provider is the bottleneck, not the platform: check the
   provider status and rate limits first.
2. Consider model selection and token optimization (smaller
   model, shorter prompts) — the #151 issue lists both as
   evaluation candidates.
3. A provider that is slow *and* expensive is a reason to
   re-evaluate the provider, not to raise the budget.

### Database Latency Alert

Database stage p95 above 500 ms.

1. Profile the queries behind the stage: missing index, N+1
   queries, or a connection pool too small for the virtual
   users.
2. Compare with the baseline: a sudden jump is a query
   regression; a gradual rise is data growth (index/partition
   work, #150).

## Interpreting a gate result

- **PASS** — every check inside budget. Safe to deploy.
- **WARNING** — something is within 80% of a budget (or a signal
  was not recorded). Deploy with a reason recorded, and re-run
  after the deploy.
- **FAIL** — a check is over budget, or the run measured nothing.
  Do not deploy. Read the check messages: they name the budget
  and the observed value.
