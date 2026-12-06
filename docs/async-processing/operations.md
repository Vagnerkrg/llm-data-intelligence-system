# Cache, Queue & Async Processing — Operations

V1.32 (#158). Runbooks for the alert rules in
`src/queue/alerts.py` and the failure modes in ADR-019-005.
Every runbook starts the same way: open the dashboard
(`GET /api/v1/async/dashboard`) and the queue-health report
(`GET /api/v1/async/reports/queue-health`) before touching
anything.

## Starting and stopping workers

```bash
python scripts/run_worker.py            # 1 worker, queue "default"
python scripts/run_worker.py --workers 3 --queues default,priority
```

Stop with Ctrl-C (SIGINT) or SIGTERM: workers finish the job in
flight (up to 30s) and then exit. A job still running at the
timeout keeps its lease and returns through lease expiry — check
the dashboard afterwards; nothing is lost, but a job may run
twice if its handler is not idempotent (see below).

## Retry

A failed job retries after `2s * 2**attempt` (2s, 4s, 8s, …)
until `max_retries` (default 3) is spent. Retries are visible in
the dashboard (`retry_count`, `jobs_failed`) and in the job
status (`GET /api/v1/async/jobs/{id}` shows `attempts` and
`last_error`). A retry that keeps failing with the same error is
a bug in the handler or its input — read `last_error`, fix the
cause, then requeue from the DLQ. Do not raise `max_retries` to
hide a systematic failure.

## Dead-letter queue (DLQ)

Jobs land in the DLQ when the retry budget is spent or when the
handler raises `UnknownJobError` repeatedly. Inspect before
acting:

```bash
curl /api/v1/async/reports/dlq        # dead jobs, ids and errors
```

- **Bad input** (validation error in `last_error`): fix the
  producer, then requeue the job only if the input is now valid.
- **Missing handler**: register the handler (the job name has no
  handler) and requeue.
- **Transient outage** (backend down): wait for the backend,
  then requeue — `POST /api/v1/async/jobs/{id}/requeue` restores
  the job with a fresh retry budget.
- **Poison job** (fails deterministically, e.g. a payload the
  handler cannot process): leave it in the DLQ and purge the
  queue if it blocks nothing else — a poison job never leaves
  the DLQ on its own, by design.

## Idempotency

Handlers must be idempotent: a job can run more than once (a
lease expiring mid-run, a requeue, a worker crash after the
effect but before the ack). If a handler has a side effect,
guard it with the job id or the idempotency key. Producers
should always send an `idempotency_key` for jobs that must not
duplicate (a retry of the enqueue returns the first job's id).

## Backpressure

When the queue hits `LLM_QUEUE_MAX_DEPTH`, enqueue is refused
(HTTP 429 `QUEUE_FULL`). That is the system working, not an
outage:

1. Check the dashboard: is the depth growing or flat? Growing
   means producers outrun workers — add workers
   (`--workers N`) or raise the cap deliberately (and watch
   memory: the memory backend holds every job in RAM).
2. Flat at the cap means workers are stuck — check worker
   health and `last_error` on recent jobs.
3. Never "fix" backpressure by deleting jobs from the queue
   unless the jobs are known to be disposable (`purge` is
   destructive and unrecoverable).

## Scaling

- **Workers**: scale the pool (`LLM_WORKER_COUNT` /
  `--workers`). Workers share one backend; the Redis backend's
  dequeue is atomic, so two workers never take the same job.
  (The memory backend is single-process: scale it by running
  one worker process per host, not by threads alone.)
- **Cache**: raise `LLM_CACHE_MAX_ENTRIES` (memory) or the Redis
  memory limit (container). A hit rate under 50% with enough
  samples means the working set does not fit — grow the cache
  or shorten the TTLs of the coldest keys.
- **Queue**: the Redis backend's depth scan is O(jobs); past
  tens of thousands of queued jobs, prefer the memory backend
  per process or shard queues by name.

## Failure recovery

| Failure | What happens | Recovery |
|---|---|---|
| Worker crash | lease expires, job returns to pending | automatic; check `last_error` |
| Queue restart (memory) | all queued jobs are lost unless snapshotted | restore from `snapshot()` / restart producers |
| Queue restart (Redis) | jobs survive in AOF | automatic on Redis restart |
| Cache restart | entries are gone (cache is ephemeral) | warm-up recomputes them; never treat the cache as storage |
| Redis down | backend raises `BackendUnavailableError` (no silent fallback) | fix Redis, or switch the deployment to the memory backends |
| Network partition | leases expire, jobs return; duplicate runs are possible | handlers must be idempotent |
| Full disk (Redis AOF) | Redis stops accepting writes | free disk, restart Redis |

## Troubleshooting

| Symptom | Check |
|---|---|
| `QUEUE_FULL` (429) | dashboard depth vs `LLM_QUEUE_MAX_DEPTH`; add workers |
| Jobs stuck in `RUNNING` | worker health (is a worker alive?); leases expire and return them |
| DLQ growing | `reports/dlq` — read `last_error` before requeueing |
| Hit rate low | cache report — requests count, TTLs, working-set size |
| `BackendUnavailableError` | Redis reachable? (`redis-cli -u $LLM_REDIS_URL ping`) — never a silent fallback |
| Workers stop immediately | `python -m src.config.runtime --strict` — invalid cache/queue config stops startup |
| Duplicate jobs | producers must send `idempotency_key`; check the claim TTL (24h) |

## Alert runbooks

| Rule | Runbook |
|---|---|
| `queue.depth.*` | Backpressure section above |
| `queue.message_age.*` | Workers are behind or stuck — check worker health |
| `queue.dlq.*` | DLQ section above |
| `processing.failure_rate.*` | Read recent `last_error`s; fix the handler or its input |
| `processing.producer_rejected.*` | Backpressure section above |
| `processing.consumer_errors.*` | Worker logs; a handler is raising |
| `cache.hit_rate.*` | Cache section of Scaling above |
| `cache.memory.*` | Raise the bound or shorten TTLs |
| `cache.eviction_rate.*` | Working set exceeds the bound — grow the cache |
| `cache.connection.critical` | Redis down — see Failure recovery |
| `worker.down.critical` | Restart the worker process; check the shutdown path |
| `worker.memory.*` | Worker RSS is high — check for a leak in a handler |
| `worker.latency.*` | A handler is slow — profile it; consider splitting the job |
| `worker.failure_rate.*` | Read recent `last_error`s |
