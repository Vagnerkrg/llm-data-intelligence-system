# ADR-019-005 - Cloud Managed Cache, Queue & Asynchronous Processing

## Status

Accepted

## Date

2026-12-05

---

# Context

Issue #155 shipped runtime configuration, #153 shipped the
provider-neutral infrastructure (container image, Compose file,
Kubernetes manifests, drift detection, IaC validation gate) and
#154 shipped the CI/CD pipeline. The API still does everything
synchronously: a request that triggers long work (agent execution,
cognitive processing, evaluation, learning, evolution) holds the
HTTP connection until it finishes, there is nowhere to put results
for reuse, and there is no way to run work in the background, retry
it, or watch it. The V1.32 cloud track (issues #150–#164) needs
cache, queue and async processing infrastructure before autoscaling
(#160), disaster recovery (#152/#161) and production readiness
(#163) can mean anything.

Two constraints shape this decision. First, there is no budget for
paid cloud (Vagner, 2026-12-05): no managed Redis, no managed
queue, no per-message billing. Everything ships free and
provider-neutral first — containers on the operator's own hardware —
and paid managed services only after the product is ready and
working. Second, the platform must keep working with zero extra
infrastructure: the in-memory backends are the default, and Redis
is an opt-in the deployment chooses.

---

# Problem

- There is no cache: repeated work (identical questions, repeated
  lookups) is recomputed every time, and there is no shared place
  to store results with a TTL.
- There is no queue: long operations block the request that started
  them, and a slow downstream step slows the whole API.
- There is no worker model: nothing consumes background work, so
  there is no retry, no dead-letter queue, no backpressure and no
  graceful shutdown story.
- There is no idempotency: a producer that retries its request
  (a timeout, a load-balancer retry) creates a duplicate job.
- There is no visibility into async work: no depths, no worker
  health, no latency, no alerts, no reports — the operator cannot
  tell whether the queue is healthy or silently growing.
- There is no cost story: the track needs cost reports, but the
  platform must never invent a provider bill for infrastructure
  that is free and local.

---

# Decision

Ship cache, queue and async processing as local-first,
provider-neutral infrastructure (issue #158):

```text
API / Application
  │ enqueue (validated, backpressure-checked, idempotent)
  ▼
Queue (memory by default, Redis when configured)
  │ lease (visibility timeout) → Worker → ack / fail
  │ fail → retry with exponential back-off → DLQ
  ▼
Workers (N threads, graceful shutdown, lease recovery)
Cache (memory by default, Redis when configured)
  ↕ Application / Workers (namespaced keys, TTL, hit-rate)
Observability (V1.28 core): depths, latencies, alerts, reports
```

## Cache (`src/cache/`)

- One contract (`CacheBackend`): `get/set/set_if_absent/delete/
  exists/delete_by_prefix/clear/stats/ping`. Values are bytes at
  the backend; the `Cache` facade serialises JSON, builds
  namespaced keys (`{namespace}:{key}`) and counts hits/misses.
- `MemoryCacheBackend`: in-process LRU, TTL-aware, bounded by
  `LLM_CACHE_MAX_ENTRIES`, thread-safe. The default.
- `RedisCacheBackend`: `redis-py`, imported lazily (importing the
  module never requires the package). Keys are prefixed, `clear()`
  only deletes this backend's own keys (never `FLUSHDB`), and the
  constructor pings the server — a deployment that points at a
  Redis that is not there fails fast at startup.
- A backend that cannot be reached raises
  `BackendUnavailableError`. Nothing silently degrades to a
  different backend: a silent fallback would hide an outage.

## Queue (`src/queue/`)

- One contract (`QueueBackend`): `enqueue/dequeue/ack/fail/get/
  depth/list_queues/list_dlq/requeue_dead/purge/
  sweep_expired_leases/oldest_pending_age_seconds`.
- `MemoryQueueBackend`: FIFO with priority, delayed jobs, leases
  and a DLQ; snapshot/restore to a JSON file is the local
  persistence story.
- `RedisQueueBackend`: jobs hash, pending sorted set (ready score
  = available-at, shifted up to 1s earlier by priority), DLQ list,
  running hash with lease deadlines, idempotency keys with TTL.
  Dequeue is atomic (Lua): pop the first ready job and lease it
  in one step, so two workers can never take the same job.
- Delivery guarantees, both backends: a job is leased, not
  deleted; a crashed worker's jobs return when the lease expires.
  A failed job retries with exponential back-off
  (`2s * 2**attempt`, configurable jitter) until its budget is
  spent, then moves to the DLQ. `requeue_dead` restores a dead job
  with a fresh budget.
- Message-schema validation: jobs are validated against a schema
  registry before enqueue (`JobSchema`: required fields and
  types). Handlers register their schema together with the
  handler, so a job kind cannot be enqueued without a contract.
  Payloads must be JSON objects under 64 KiB.
- Idempotency: an `idempotency_key` claims the job once (24h TTL,
  backed by the cache backend); a second enqueue with the same key
  returns the first job's id.
- Backpressure: `LLM_QUEUE_MAX_DEPTH` caps the depth per queue.
  Past the cap, enqueue is refused with `BackpressureError`
  (the API maps it to 429) or waits for room up to a timeout.
  Jobs are never silently dropped.

## Workers (`src/queue/workers.py`)

- One worker leases one job at a time, runs its handler and acks
  it — or fails it (retry or DLQ). Handlers are plain callables
  in a registry. The platform ships `noop` (pipeline validation)
  and the cache-maintenance handlers (`cache.invalidate`,
  `cache.warm`); the Agent Runtime registers its own handlers as
  it adopts the queue.
- Graceful shutdown: `stop()` stops taking new jobs and waits for
  the job in flight (up to the shutdown timeout). A job still
  running when the timeout expires keeps its lease and returns
  through lease expiry — never silently lost.
- Worker health (state, current job, processed/failed counts, CPU
  time, RSS) is observable through the platform snapshot.

## Observability of async work

- `AsyncProcessingPlatform` (`src/queue/platform.py`) composes
  cache, queue, workers, alerts and reports. It records worker
  events into bounded series used by the dashboard, the capacity
  report and the latency alerts.
- Dashboard data (`src/queue/dashboard.py`): queue depth, jobs by
  state, retry count, DLQ size, worker count and health,
  processing latency (p50/p95), cache hit rate and usage. A
  missing signal reads as "no data", never as an invented zero.
- Alerts (`src/queue/alerts.py`): 22 declarative rules — queue
  depth, message age, DLQ size, processing failure rate,
  producer rejections, consumer errors, cache hit rate, cache
  memory, cache evictions, cache connection, worker down, worker
  memory, worker latency, worker failure rate. Level rules fire
  on absolute values; delta rules fire when a counter grew since
  the last evaluation; every rule needs enough samples, or it
  stays silent. Fired alerts are suppressed for a cooldown.
- Reports (`src/queue/reports.py`): the seven reports issue #158
  asks for — queue health, worker, cache, async processing, DLQ,
  capacity, cost. Capacity projects from observed rates and says
  "insufficient data" with fewer than two samples. Cost is local
  accounting: every unit price is 0.0, every total is 0.0 — the
  platform never invents a provider bill.
- API (`src/api/routes_async.py`, `/api/v1/async/*`): health,
  dashboard, queue depths, enqueue (202), job status, requeue,
  cache stats, cache invalidation, reports, alerts. Reads accept
  the read-only key; state changes need the `execute` scope; all
  endpoints are rate-limited. Job payloads are never returned.

## Configuration (`src/config/runtime.py`, `src/cache/config.py`)

- `LLM_CACHE_BACKEND` / `LLM_QUEUE_BACKEND`: `memory` (default)
  or `redis`. `LLM_REDIS_URL` (default
  `redis://localhost:6379/0`), `LLM_CACHE_DEFAULT_TTL_SECONDS`,
  `LLM_CACHE_MAX_ENTRIES`, `LLM_WORKER_COUNT`,
  `LLM_QUEUE_MAX_DEPTH`, `LLM_JOB_MAX_RETRIES`.
- Invalid values are configuration violations (the fail-closed
  gate in `python -m src.config.runtime --strict` stops startup).
- The Redis URL is never logged or reported: the config report
  only records whether a URL is set. A URL may carry a password;
  the password is masked everywhere it could appear.

## Infrastructure (local, free, provider-neutral)

- `docker-compose.yml`: a `redis` service (redis:7-alpine,
  append-only persistence on a named volume, healthcheck,
  localhost-only binding `127.0.0.1:6379`, no password by
  design). The api service depends on it for startup ordering
  only — it must serve even when Redis is down.
- `k8s/redis-deployment.yaml`, `k8s/redis-service.yaml`,
  `k8s/redis-pvc.yaml`: one replica, `redis-cli ping` probes,
  resource requests/limits, non-root (uid 999), ClusterIP-only,
  1Gi PVC (cluster default storage class — provider-neutral).
- `scripts/validate_iac.py` (the CI gate) now checks the Redis
  service and manifests too. The CI workflow itself is unchanged
  (the app has no Workflows permission): the security job already
  runs the validator and the test suite, so the new checks ride
  the existing pipeline.
- `scripts/run_worker.py`: operator entrypoint for the workers
  (`--workers N --queues a,b`), SIGINT/SIGTERM graceful shutdown.

---

# Consequences

- The platform can run long work in the background, retry it and
  watch it, without any paid service and without changing the
  synchronous API contract: existing endpoints keep working
  exactly as before.
- Local-first defaults keep the developer experience unchanged:
  `docker compose up` gains a Redis container, but the API works
  with the memory backends even if Redis never starts.
- The queue is generic infrastructure, not an execution engine:
  the Agent Runtime is not wired to it yet. Handlers register
  through the registry; async execution of agent runs is the
  follow-up, not something this issue fakes.
- The Redis backend's priority is approximate (score = ready time
  shifted up to 1s by priority) and its enqueue idempotency has a
  narrow race between the NX claim and the job store. Both are
  documented in `docs/async-processing/architecture.md`; exact
  priority and atomic enqueue are follow-ups for multi-replica
  workers.
- CPU alerting needs a sampling window (a rate, not a level) and
  is follow-up work with the #159 metrics pipeline; the worker
  rules cover what the snapshot carries today.
- Encryption in transit to Redis (TLS) is out of scope for the
  local deployment: Compose binds localhost only, Kubernetes
  uses ClusterIP only, and nothing is exposed. A shared or
  managed Redis must bring its own TLS/auth (issues #156/#157).

---

# Out of scope (blocked, needs a decision from Vagner)

- A paid managed Redis/queue (no budget — see Context).
- Wiring agent execution through the queue (async execution is
  the follow-up; it changes API semantics and needs its own
  design).
- Multi-replica workers with exact priority ordering.
- TLS to Redis for shared deployments.

---

# Tests

- `tests/test_cache/`: memory backend (TTL, LRU, eviction,
  set-if-absent, prefix invalidation), Redis backend against a
  fake client (enqueue/dequeue/ack/fail/DLQ/idempotency), facade
  (namespaces, JSON, `get_or_compute`), config validation.
- `tests/test_queue/`: jobs and schema validation, memory backend
  (priority, delay, lease recovery, retry budget, DLQ, requeue,
  snapshot/restore), Redis backend against a fake client,
  workers (run_once, retry, unknown job, graceful shutdown,
  pool), backpressure (reject/wait), idempotency, alerts
  (level/delta/no-data/cooldown), reports (all seven, capacity
  with and without history, cost is zero), dashboard, platform
  (enqueue end to end, snapshot, health, reports, alerts).
- `tests/test_api/test_async_api.py`: the `/api/v1/async/*`
  contract (auth scopes, enqueue 202, validation 400,
  backpressure 429, job status 404, requeue, cache stats and
  invalidation, reports, alerts) with dependency overrides that
  are cleaned up after every test.
- `tests/test_config/`: the new runtime variables (parsing,
  validation, no secret in the report).
- `tests/test_deployment/`: Redis in Compose (localhost-only,
  healthcheck, volume) and in k8s (probes, resources, non-root,
  ClusterIP, PVC); `validate_iac.py` passes (30 checks).
- Full suite: 1.420 tests on main + new tests, 0 failures.
