# Cache, Queue & Asynchronous Processing — Architecture

V1.32 (#158) — ADR-019-005. Free, provider-neutral, local-first:
in-memory backends by default, Redis in a local container when the
deployment asks for it. No managed service, no per-message billing.

```text
API / Application
  │ enqueue (schema-checked, backpressure-checked, idempotent)
  ▼
Queue ── lease ──► Worker ── ack / fail
  │                  │ retry (back-off) → DLQ
  ▼                  ▼
Persistence    Observability (depths, latency, alerts, reports)
Cache ⇄ Application / Workers (namespaced keys, TTL, hit-rate)
```

## Cache

| | Memory (default) | Redis |
|---|---|---|
| Module | `src/cache/backends.py:MemoryCacheBackend` | `src/cache/backends.py:RedisCacheBackend` |
| Bounds | `LLM_CACHE_MAX_ENTRIES` (LRU) | server memory (no local bound) |
| TTL | per key, lazy expiry on read | native `EX` |
| Persistence | none (ephemeral by design) | AOF (`--appendonly yes`) on a volume |
| Needs | nothing | `redis` package + reachable server |

The `Cache` facade (`src/cache/cache.py`) is the only thing
application code uses: it builds namespaced keys
(`{namespace}:{key}`), serialises values as JSON, and counts
hits/misses. Keys must be non-empty strings without whitespace
(max 250 chars). Values must be JSON-serialisable; raw bytes go
through `get_bytes`/`set_bytes`.

Rules:

- A miss returns `None` (or the caller's default) — never an
  invented value.
- A backend that cannot be reached raises
  `BackendUnavailableError`. The platform never silently falls
  back to another backend: a silent fallback hides an outage.
- `clear()` only deletes the backend's own keys. The Redis
  backend never runs `FLUSHDB`/`FLUSHALL` (a shared Redis would
  lose other applications' data).
- The Redis URL may carry a password; it is masked everywhere
  (see `src/cache/config.py:redact_redis_url`). The config report
  only records whether a URL is set.

## Queue

A job (`src/queue/jobs.py:Job`) is a name, a JSON payload, a
queue, an idempotency key, a retry budget and a priority. Payloads
must be JSON objects under 64 KiB. The name selects the handler;
the payload is validated against the job's schema before enqueue
(`JobSchema`: required fields and types). Unknown job names are
rejected — a job kind cannot be enqueued without a contract.

| | Memory (default) | Redis |
|---|---|---|
| Module | `src/queue/backends.py:MemoryQueueBackend` | `src/queue/backends.py:RedisQueueBackend` |
| Pending | heap (-priority, ready-at) | zset, score = ready-at (see below) |
| Running | dict job → lease deadline | hash job → lease deadline |
| Dead | list | list |
| Persistence | JSON snapshot/restore | AOF on a volume |

Delivery guarantees (both backends):

1. **Lease, don't delete.** Dequeue marks the job `RUNNING` and
   sets a lease deadline (default 30s). `ack` completes it.
2. **Crash recovery is lease expiry.** A worker that dies
   mid-job never acks; the lease expires and the job returns to
   pending (`sweep_expired_leases`). No job is lost to a crash.
3. **Retry with back-off.** `fail` retries after
   `2s * 2**attempt` (plus optional jitter) until the budget
   (`max_retries`, default 3) is spent; then the job goes to the
   DLQ with its last error. `requeue_dead` restores a dead job
   with a fresh budget.
4. **Idempotency.** An `idempotency_key` claims the job once
   (24h TTL). A second enqueue with the same key returns the
   first job's id while that job is still alive.

Known approximations (documented, not hidden):

- **Redis priority is approximate.** A sorted set carries one
  score per member, so the score is the ready time shifted up to
  1s earlier by priority (higher priority wins ties inside a
  1s window). Exact priority ordering is follow-up work for
  multi-replica workers.
- **Redis enqueue idempotency has a narrow race** between the
  NX claim and the job store (a concurrent duplicate may get an
  id for a job that lands microseconds later). The duplicate
  itself is still impossible — the claim is atomic.
- **Depth scans are O(jobs)** on the Redis backend (the depth
  report reads the jobs hash). Fine at local scale; a counter
  cache is the follow-up if the queue grows large.

## Workers

`src/queue/workers.py`: a worker leases one job at a time, runs
its handler and acks it — or fails it. Handlers are plain
callables in a registry (`HandlerRegistry`); the platform ships
`noop`, `cache.invalidate` and `cache.warm`. The Agent Runtime
registers its own handlers as it adopts the queue — async
execution of agent runs is the follow-up, not something this
issue fakes.

Graceful shutdown: `Worker.stop()` stops taking new jobs and
waits for the job in flight (default 30s). A job still running
when the timeout expires keeps its lease and returns through
lease expiry. `WorkerPool` runs N workers over the same backend
and registry; `scripts/run_worker.py` is the operator entrypoint
(`--workers N --queues a,b`, SIGINT/SIGTERM aware).

## Backpressure

`LLM_QUEUE_MAX_DEPTH` (default 1000) caps the depth per queue.
Past the cap, `enqueue_with_backpressure` refuses with
`BackpressureError` (the API maps it to 429) or waits for room
up to a timeout. Jobs are never silently dropped.

## Security

- Least privilege: Redis runs as uid 999 (k8s) / the `redis`
  user (container), non-root, `ClusterIP`-only in Kubernetes,
  `127.0.0.1`-only in Compose. No password in any manifest.
- Private connectivity: nothing in this issue is exposed beyond
  the host (Compose) or the cluster (Kubernetes). The IaC gate
  (`scripts/validate_iac.py`) asserts the localhost binding and
  the ClusterIP type.
- Secrets: the Redis URL is the only value that may carry one,
  and it is masked in logs and reports. Job payloads are never
  logged in full; the platform logs job ids, names and queues
  only.
- TLS to Redis is out of scope for the local deployment (see
  ADR-019-005): a shared or managed Redis must bring its own
  TLS/auth (issues #156/#157).

## Observability of async work

- `AsyncProcessingPlatform` (`src/queue/platform.py`) composes
  cache, queue, workers, alerts and reports. Workers report
  completions/failures/durations through a metrics sink; the
  platform keeps bounded series (1000 latencies, 120 capacity
  samples) for the dashboard, the capacity report and the
  latency alerts.
- Dashboard (`src/queue/dashboard.py`): depth, jobs by state,
  retries, DLQ size, workers, p50/p95 latency, hit rate, usage.
  Missing signals read as "no data".
- Alerts (`src/queue/alerts.py`): 22 declarative rules with
  owner and runbook; level rules (depth, DLQ, hit rate) and
  delta rules (producer rejections, consumer errors); cooldown
  dedup (5 minutes).
- Reports (`src/queue/reports.py`): queue health, worker, cache,
  async processing, DLQ, capacity, cost. Capacity projects from
  observed rates and says "insufficient data" with fewer than
  two samples. Cost is local accounting (all prices 0.0).
- API (`src/api/routes_async.py`): `GET /api/v1/async/health`,
  `/dashboard`, `/queue`, `/cache/stats`, `/reports/{name}`,
  `/alerts`, `GET /jobs/{id}`, `POST /jobs` (202),
  `POST /jobs/{id}/requeue`, `POST /cache/invalidate`. Reads
  accept the read-only key; state changes need `execute` scope.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `LLM_CACHE_BACKEND` | `memory` | `memory` or `redis` |
| `LLM_QUEUE_BACKEND` | `memory` | `memory` or `redis` |
| `LLM_REDIS_URL` | `redis://localhost:6379/0` | Redis URL (password allowed, masked) |
| `LLM_CACHE_DEFAULT_TTL_SECONDS` | `300` | default TTL for cache entries |
| `LLM_CACHE_MAX_ENTRIES` | `1000` | memory backend bound (LRU) |
| `LLM_WORKER_COUNT` | `1` | workers in the pool |
| `LLM_QUEUE_MAX_DEPTH` | `1000` | backpressure cap per queue |
| `LLM_JOB_MAX_RETRIES` | `3` | retries after the first attempt |

Invalid values are configuration violations — the fail-closed
gate (`python -m src.config.runtime --strict`, run by the Docker
entrypoint and CI) stops startup.
