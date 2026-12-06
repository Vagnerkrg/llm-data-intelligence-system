"""Queue backends for the V1.32 cloud track (issue #158).

Two backends share one contract:

- :class:`MemoryQueueBackend` — in-process FIFO with priority,
  delayed jobs, leases and a dead-letter queue. The default: the
  platform works with zero extra infrastructure.
- :class:`RedisQueueBackend` — Redis lists/sorted-sets/hashes over
  ``redis-py`` (imported lazily). Used when the deployment runs the
  local Redis container from ``docker-compose.yml``.

Delivery guarantees, both backends:

- a job is leased, not deleted, on dequeue; the lease deadline is
  the recovery point — a crashed worker's jobs come back when the
  lease expires (``sweep_expired_leases``);
- a failed job is retried with exponential back-off until its retry
  budget is spent, then it moves to the dead-letter queue;
- an idempotency key never enqueues the same logical job twice while
  the first copy is still alive.

Backends never invent data: a backend that cannot be reached raises
:class:`BackendUnavailableError` instead of silently dropping jobs.
"""

from __future__ import annotations

import heapq
import json
import random
import threading
import time
from dataclasses import dataclass, field

from src.cache.backends import BackendUnavailableError
from src.queue.jobs import Job, JobStatus, JobValidationError

#: How long an idempotency claim lives (a re-run after this is a new job).
IDEMPOTENCY_TTL_SECONDS = 24 * 3600

#: Base delay before the first retry; doubled on every attempt.
RETRY_BASE_SECONDS = 2.0


class QueueError(RuntimeError):
    """A queue operation failed (bad job, unknown job, backend down)."""


@dataclass
class QueueDepths:
    """Job counts for one queue, by status."""

    pending: int = 0
    running: int = 0
    retrying: int = 0
    completed: int = 0
    failed: int = 0
    dead: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "pending": self.pending,
            "running": self.running,
            "retrying": self.retrying,
            "completed": self.completed,
            "failed": self.failed,
            "dead": self.dead,
            "total": (
                self.pending
                + self.running
                + self.retrying
                + self.completed
                + self.failed
                + self.dead
            ),
        }


def retry_delay_seconds(attempt: int, *, base: float = RETRY_BASE_SECONDS, jitter_seconds: float = 0.0) -> float:
    """Exponential back-off for ``attempt`` (1-based), plus jitter."""
    delay = base * (2 ** max(attempt - 1, 0))
    if jitter_seconds:
        delay += random.uniform(0, jitter_seconds)
    return delay


class QueueBackend:
    """Contract every queue backend implements."""

    backend_name = "base"

    def enqueue(self, job: Job) -> str:
        raise NotImplementedError

    def dequeue(self, queue: str, *, lease_seconds: float = 30.0) -> Job | None:
        raise NotImplementedError

    def ack(self, job_id: str) -> bool:
        raise NotImplementedError

    def fail(self, job_id: str, error: str) -> JobStatus:
        """Mark a job failed; retry it or move it to the DLQ. Returns the new status."""
        raise NotImplementedError

    def get(self, job_id: str) -> Job | None:
        raise NotImplementedError

    def depth(self, queue: str) -> QueueDepths:
        raise NotImplementedError

    def list_queues(self) -> list[str]:
        raise NotImplementedError

    def list_dlq(self, queue: str) -> list[Job]:
        raise NotImplementedError

    def requeue_dead(self, job_id: str) -> bool:
        """Move a dead job back to pending with a fresh retry budget."""
        raise NotImplementedError

    def purge(self, queue: str) -> int:
        """Delete every job in ``queue`` (pending, running, DLQ)."""
        raise NotImplementedError

    def sweep_expired_leases(self) -> int:
        """Return leased jobs whose lease expired to pending."""
        raise NotImplementedError

    def oldest_pending_age_seconds(self, queue: str) -> float | None:
        """Age of the oldest pending job, or None when the queue is empty."""
        return None

    def ping(self) -> bool:
        return True


@dataclass
class _MemoryQueueState:
    """All state for one in-memory queue."""

    jobs: dict[str, Job] = field(default_factory=dict)
    pending: list = field(default_factory=list)  # heap (-priority, available_at, seq, job_id)
    running: dict[str, float] = field(default_factory=dict)  # job_id -> lease deadline (monotonic)
    dlq: list[str] = field(default_factory=list)
    completed: int = 0
    failed: int = 0
    seq: int = 0


class MemoryQueueBackend(QueueBackend):
    """In-process queue: FIFO with priority, delays, leases and DLQ.

    All state lives in memory and is guarded by one lock, so the
    backend is safe to share between worker threads. State can be
    snapshotted to a JSON file (:meth:`snapshot`) and restored
    (:meth:`restore`) — that is the local persistence story for the
    memory backend (the Redis backend persists in the server).
    """

    backend_name = "memory"

    def __init__(
        self,
        *,
        retry_base_seconds: float = RETRY_BASE_SECONDS,
        retry_jitter_seconds: float = 0.0,
    ) -> None:
        self.retry_base_seconds = retry_base_seconds
        self.retry_jitter_seconds = retry_jitter_seconds
        self._queues: dict[str, _MemoryQueueState] = {}
        self._idem: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    # -- helpers ---------------------------------------------------------

    def _state(self, queue: str) -> _MemoryQueueState:
        state = self._queues.get(queue)
        if state is None:
            state = _MemoryQueueState()
            self._queues[queue] = state
        return state

    def _find(self, job_id: str) -> tuple[str, _MemoryQueueState, Job] | None:
        for name, state in self._queues.items():
            job = state.jobs.get(job_id)
            if job is not None:
                return name, state, job
        return None

    def _sweep_locked(self, state: _MemoryQueueState) -> int:
        now = time.monotonic()
        expired = [
            job_id
            for job_id, deadline in state.running.items()
            if deadline <= now
        ]
        for job_id in expired:
            del state.running[job_id]
            job = state.jobs.get(job_id)
            if job is None:
                continue
            job.status = (
                JobStatus.RETRYING if job.attempts else JobStatus.PENDING
            )
            job.touch()
            state.seq += 1
            heapq.heappush(
                state.pending,
                (-job.priority, now, state.seq, job_id),
            )
        return len(expired)

    # -- QueueBackend ----------------------------------------------------

    def enqueue(self, job: Job) -> str:
        problems = job.validate()
        if problems:
            raise JobValidationError("; ".join(problems))
        now = time.monotonic()
        with self._lock:
            if job.idempotency_key:
                claimed = self._idem.get(job.idempotency_key)
                if claimed is not None:
                    existing_id, expires_at = claimed
                    if now < expires_at:
                        found = self._find(existing_id)
                        if found is not None and not found[2].status.is_terminal:
                            return existing_id
                self._idem[job.idempotency_key] = (
                    job.job_id,
                    now + IDEMPOTENCY_TTL_SECONDS,
                )
            state = self._state(job.queue)
            if job.job_id in state.jobs:
                raise JobValidationError(
                    f"job {job.job_id!r} already exists in queue {job.queue!r}"
                )
            available_at = now
            if job.available_at is not None:
                try:
                    available_at = max(
                        now,
                        time.monotonic()
                        + (
                            _parse_iso(job.available_at) - _now_iso_epoch()
                        ),
                    )
                except ValueError:
                    available_at = now
            job.status = JobStatus.PENDING
            job.touch()
            state.jobs[job.job_id] = job
            state.seq += 1
            heapq.heappush(
                state.pending,
                (-job.priority, available_at, state.seq, job.job_id),
            )
            return job.job_id

    def dequeue(
        self, queue: str, *, lease_seconds: float = 30.0
    ) -> Job | None:
        if lease_seconds < 1:
            raise QueueError("lease_seconds must be positive")
        now = time.monotonic()
        with self._lock:
            state = self._state(queue)
            self._sweep_locked(state)
            held_back: list = []
            chosen: Job | None = None
            while state.pending:
                entry = heapq.heappop(state.pending)
                _, available_at, _, job_id = entry
                if available_at <= now:
                    chosen = state.jobs.get(job_id)
                    break
                held_back.append(entry)
            for entry in held_back:
                heapq.heappush(state.pending, entry)
            if chosen is None:
                return None
            chosen.status = JobStatus.RUNNING
            chosen.attempts += 1
            chosen.touch()
            state.running[chosen.job_id] = now + lease_seconds
            return chosen

    def ack(self, job_id: str) -> bool:
        with self._lock:
            found = self._find(job_id)
            if found is None:
                return False
            _, state, job = found
            state.running.pop(job_id, None)
            job.status = JobStatus.COMPLETED
            job.touch()
            state.completed += 1
            return True

    def fail(self, job_id: str, error: str) -> JobStatus:
        with self._lock:
            found = self._find(job_id)
            if found is None:
                raise QueueError(f"unknown job {job_id!r}")
            _, state, job = found
            state.running.pop(job_id, None)
            job.last_error = error[:500]
            if job.attempts > job.max_retries:
                job.status = JobStatus.DEAD
                job.touch()
                state.dlq.append(job_id)
                state.failed += 1
            else:
                job.status = JobStatus.RETRYING
                job.touch()
                delay = retry_delay_seconds(
                    job.attempts,
                    base=self.retry_base_seconds,
                    jitter_seconds=self.retry_jitter_seconds,
                )
                state.seq += 1
                heapq.heappush(
                    state.pending,
                    (
                        -job.priority,
                        time.monotonic() + delay,
                        state.seq,
                        job_id,
                    ),
                )
                state.failed += 1
            return job.status

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            found = self._find(job_id)
            return found[2] if found else None

    def depth(self, queue: str) -> QueueDepths:
        with self._lock:
            state = self._state(queue)
            counts = QueueDepths(completed=state.completed, failed=state.failed)
            for job in state.jobs.values():
                if job.status is JobStatus.PENDING:
                    counts.pending += 1
                elif job.status is JobStatus.RUNNING:
                    counts.running += 1
                elif job.status is JobStatus.RETRYING:
                    counts.retrying += 1
                elif job.status is JobStatus.DEAD:
                    counts.dead += 1
            return counts

    def list_queues(self) -> list[str]:
        with self._lock:
            return sorted(self._queues)

    def list_dlq(self, queue: str) -> list[Job]:
        with self._lock:
            state = self._state(queue)
            return [
                state.jobs[job_id]
                for job_id in state.dlq
                if job_id in state.jobs
            ]

    def requeue_dead(self, job_id: str) -> bool:
        with self._lock:
            found = self._find(job_id)
            if found is None:
                return False
            _, state, job = found
            if job.status is not JobStatus.DEAD:
                return False
            job.status = JobStatus.PENDING
            job.attempts = 0
            job.last_error = None
            job.touch()
            state.dlq = [j for j in state.dlq if j != job_id]
            state.seq += 1
            heapq.heappush(
                state.pending,
                (-job.priority, time.monotonic(), state.seq, job_id),
            )
            return True

    def purge(self, queue: str) -> int:
        with self._lock:
            state = self._queues.pop(queue, None)
            if state is None:
                return 0
            return len(state.jobs)

    def sweep_expired_leases(self) -> int:
        with self._lock:
            return sum(
                self._sweep_locked(state)
                for state in self._queues.values()
            )

    def oldest_pending_age_seconds(self, queue: str) -> float | None:
        with self._lock:
            state = self._state(queue)
            now = time.time()
            oldest: float | None = None
            for job in state.jobs.values():
                if job.status not in (
                    JobStatus.PENDING,
                    JobStatus.RETRYING,
                ):
                    continue
                try:
                    created = _parse_iso(job.created_at)
                except ValueError:
                    continue
                age = now - created
                oldest = age if oldest is None else max(oldest, age)
            return oldest

    # -- persistence -----------------------------------------------------

    def snapshot(self, path: str) -> dict[str, int]:
        """Persist every job to a JSON file; return counts per queue."""
        with self._lock:
            payload = {
                name: {
                    "jobs": [job.to_dict() for job in state.jobs.values()],
                    "dlq": list(state.dlq),
                    "completed": state.completed,
                    "failed": state.failed,
                }
                for name, state in self._queues.items()
            }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        return {name: len(data["jobs"]) for name, data in payload.items()}

    def restore(self, path: str) -> dict[str, int]:
        """Load a snapshot written by :meth:`snapshot`."""
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        restored: dict[str, int] = {}
        with self._lock:
            for name, data in payload.items():
                state = self._state(name)
                for raw in data["jobs"]:
                    job = Job.from_dict(raw)
                    state.jobs[job.job_id] = job
                    if job.status in (
                        JobStatus.PENDING,
                        JobStatus.RETRYING,
                    ):
                        state.seq += 1
                        heapq.heappush(
                            state.pending,
                            (
                                -job.priority,
                                time.monotonic(),
                                state.seq,
                                job.job_id,
                            ),
                        )
                state.dlq = list(data.get("dlq", []))
                state.completed = data.get("completed", 0)
                state.failed = data.get("failed", 0)
                restored[name] = len(data["jobs"])
        return restored


def _parse_iso(value: str) -> float:
    from datetime import datetime

    return datetime.fromisoformat(value).timestamp()


def _now_iso_epoch() -> float:
    return time.time()


#: Lua script: atomically pop the first ready job and lease it.
#: KEYS[1] pending zset, KEYS[2] jobs hash, KEYS[3] running hash.
#: ARGV[1] now (epoch seconds, float), ARGV[2] lease deadline (epoch).
DEQUEUE_LUA = """
local ready = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1], 'LIMIT', 0, 1)
if #ready == 0 then return nil end
local job_id = ready[1]
redis.call('ZREM', KEYS[1], job_id)
redis.call('HSET', KEYS[3], job_id, ARGV[2])
return redis.call('HGET', KEYS[2], job_id)
"""


class RedisQueueBackend(QueueBackend):
    """Redis-backed queue (lists/zsets/hashes over ``redis-py``).

    Layout under ``{prefix}`` (default ``llm``):

    - ``{prefix}:jobs`` — hash job_id -> job JSON;
    - ``{prefix}:q:{queue}:pending`` — zset job_id -> ready score
      (available-at epoch, shifted up to 1s earlier by priority);
    - ``{prefix}:q:{queue}:dlq`` — list of dead job ids;
    - ``{prefix}:q:{queue}:running`` — hash job_id -> lease deadline;
    - ``{prefix}:idem:{key}`` — string job_id, set NX with TTL;
    - ``{prefix}:stats:{queue}`` — hash of completed/failed counters.

    The constructor pings the server: a deployment that points at a
    Redis that is not there fails fast instead of losing jobs later.
    Every operation translates a Redis error into
    :class:`BackendUnavailableError`.
    """

    backend_name = "redis"

    def __init__(
        self,
        url: str,
        *,
        key_prefix: str = "llm",
        retry_base_seconds: float = RETRY_BASE_SECONDS,
        retry_jitter_seconds: float = 0.0,
        client=None,
    ) -> None:
        if not url:
            raise ValueError("a Redis URL is required for the redis backend")
        self.url = url
        self.key_prefix = key_prefix
        self.retry_base_seconds = retry_base_seconds
        self.retry_jitter_seconds = retry_jitter_seconds
        if client is not None:
            self._client = client
        else:
            try:
                import redis
            except ImportError as exc:  # pragma: no cover - import guard
                raise BackendUnavailableError(
                    "redis backend needs the 'redis' package installed "
                    "('pip install redis'); the memory backend works "
                    "without it",
                    backend="redis",
                ) from exc
            try:
                self._client = redis.Redis.from_url(
                    url,
                    socket_connect_timeout=2.0,
                    socket_timeout=2.0,
                    decode_responses=True,
                )
            except Exception as exc:
                raise BackendUnavailableError(
                    f"cannot create Redis client: {exc}",
                    backend="redis",
                ) from exc
        try:
            self._client.ping()
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis is unreachable: {exc}",
                backend="redis",
            ) from exc

    # -- key helpers -----------------------------------------------------

    def _jobs_key(self) -> str:
        return f"{self.key_prefix}:jobs"

    def _pending_key(self, queue: str) -> str:
        return f"{self.key_prefix}:q:{queue}:pending"

    def _dlq_key(self, queue: str) -> str:
        return f"{self.key_prefix}:q:{queue}:dlq"

    def _running_key(self, queue: str) -> str:
        return f"{self.key_prefix}:q:{queue}:running"

    def _stats_key(self, queue: str) -> str:
        return f"{self.key_prefix}:stats:{queue}"

    def _idem_key(self, key: str) -> str:
        return f"{self.key_prefix}:idem:{key}"

    def _wrap(self, exc: Exception, operation: str) -> BackendUnavailableError:
        return BackendUnavailableError(
            f"Redis {operation} failed: {exc}", backend="redis"
        )

    @staticmethod
    def _score(job: Job, available_at: float) -> float:
        """Ready score: available-at, up to 1s earlier for priority."""
        priority = max(-1000, min(1000, job.priority))
        return available_at - (priority * 0.001)

    # -- QueueBackend ----------------------------------------------------

    def enqueue(self, job: Job) -> str:
        problems = job.validate()
        if problems:
            raise JobValidationError("; ".join(problems))
        now = time.time()
        available_at = now
        if job.available_at is not None:
            try:
                available_at = max(now, _parse_iso(job.available_at))
            except ValueError:
                available_at = now
        try:
            if job.idempotency_key:
                claimed = self._client.set(
                    self._idem_key(job.idempotency_key),
                    job.job_id,
                    nx=True,
                    ex=IDEMPOTENCY_TTL_SECONDS,
                )
                if not claimed:
                    existing = self._client.get(
                        self._idem_key(job.idempotency_key)
                    )
                    if existing:
                        found = self.get(existing)
                        if found is not None and not found.status.is_terminal:
                            return existing
            job.status = JobStatus.PENDING
            job.touch()
            pipe = self._client.pipeline()
            pipe.hset(
                self._jobs_key(), job.job_id, json.dumps(job.to_dict())
            )
            pipe.zadd(
                self._pending_key(job.queue),
                {job.job_id: self._score(job, available_at)},
            )
            pipe.execute()
        except BackendUnavailableError:
            raise
        except Exception as exc:
            raise self._wrap(exc, "ENQUEUE") from exc
        return job.job_id

    def dequeue(
        self, queue: str, *, lease_seconds: float = 30.0
    ) -> Job | None:
        if lease_seconds < 1:
            raise QueueError("lease_seconds must be positive")
        self.sweep_expired_leases_for(queue)
        now = time.time()
        try:
            raw = self._client.eval(
                DEQUEUE_LUA,
                3,
                self._pending_key(queue),
                self._jobs_key(),
                self._running_key(queue),
                now,
                now + lease_seconds,
            )
        except Exception as exc:
            raise self._wrap(exc, "DEQUEUE") from exc
        if raw is None:
            return None
        job = Job.from_dict(json.loads(raw))
        job.status = JobStatus.RUNNING
        job.attempts += 1
        job.touch()
        try:
            self._client.hset(
                self._jobs_key(), job.job_id, json.dumps(job.to_dict())
            )
        except Exception as exc:
            raise self._wrap(exc, "DEQUEUE") from exc
        return job

    def ack(self, job_id: str) -> bool:
        try:
            job = self.get(job_id)
            if job is None:
                return False
            job.status = JobStatus.COMPLETED
            job.touch()
            pipe = self._client.pipeline()
            pipe.hset(
                self._jobs_key(), job_id, json.dumps(job.to_dict())
            )
            pipe.hdel(self._running_key(job.queue), job_id)
            pipe.hincrby(self._stats_key(job.queue), "completed", 1)
            pipe.execute()
        except BackendUnavailableError:
            raise
        except Exception as exc:
            raise self._wrap(exc, "ACK") from exc
        return True

    def fail(self, job_id: str, error: str) -> JobStatus:
        try:
            job = self.get(job_id)
            if job is None:
                raise QueueError(f"unknown job {job_id!r}")
            job.last_error = error[:500]
            pipe = self._client.pipeline()
            pipe.hdel(self._running_key(job.queue), job_id)
            pipe.hincrby(self._stats_key(job.queue), "failed", 1)
            if job.attempts > job.max_retries:
                job.status = JobStatus.DEAD
                job.touch()
                pipe.hset(
                    self._jobs_key(), job_id, json.dumps(job.to_dict())
                )
                pipe.lpush(self._dlq_key(job.queue), job_id)
            else:
                job.status = JobStatus.RETRYING
                job.touch()
                delay = retry_delay_seconds(
                    job.attempts,
                    base=self.retry_base_seconds,
                    jitter_seconds=self.retry_jitter_seconds,
                )
                pipe.hset(
                    self._jobs_key(), job_id, json.dumps(job.to_dict())
                )
                pipe.zadd(
                    self._pending_key(job.queue),
                    {job_id: self._score(job, time.time() + delay)},
                )
            pipe.execute()
        except BackendUnavailableError:
            raise
        except QueueError:
            raise
        except Exception as exc:
            raise self._wrap(exc, "FAIL") from exc
        return job.status

    def get(self, job_id: str) -> Job | None:
        try:
            raw = self._client.hget(self._jobs_key(), job_id)
        except Exception as exc:
            raise self._wrap(exc, "GET") from exc
        if raw is None:
            return None
        return Job.from_dict(json.loads(raw))

    def depth(self, queue: str) -> QueueDepths:
        try:
            pending = self._client.zcard(self._pending_key(queue))
            running = self._client.hlen(self._running_key(queue))
            dead = self._client.llen(self._dlq_key(queue))
            stats = self._client.hgetall(self._stats_key(queue)) or {}
            jobs = self._client.hgetall(self._jobs_key()) or {}
        except Exception as exc:
            raise self._wrap(exc, "DEPTH") from exc
        counts = QueueDepths(
            pending=int(pending),
            running=int(running),
            dead=int(dead),
            completed=int(stats.get("completed", 0)),
            failed=int(stats.get("failed", 0)),
        )
        for raw in jobs.values():
            try:
                job = Job.from_dict(json.loads(raw))
            except (ValueError, KeyError):
                continue
            if job.queue != queue:
                continue
            if job.status is JobStatus.RETRYING:
                counts.retrying += 1
        return counts

    def list_queues(self) -> list[str]:
        try:
            keys = list(
                self._client.scan_iter(match=f"{self.key_prefix}:q:*:pending")
            )
        except Exception as exc:
            raise self._wrap(exc, "LIST") from exc
        return sorted({key.split(":")[2] for key in keys})

    def list_dlq(self, queue: str) -> list[Job]:
        try:
            ids = self._client.lrange(self._dlq_key(queue), 0, -1) or []
        except Exception as exc:
            raise self._wrap(exc, "DLQ") from exc
        return [job for job_id in ids if (job := self.get(job_id))]

    def requeue_dead(self, job_id: str) -> bool:
        try:
            job = self.get(job_id)
            if job is None or job.status is not JobStatus.DEAD:
                return False
            job.status = JobStatus.PENDING
            job.attempts = 0
            job.last_error = None
            job.touch()
            pipe = self._client.pipeline()
            pipe.hset(
                self._jobs_key(), job_id, json.dumps(job.to_dict())
            )
            pipe.lrem(self._dlq_key(job.queue), 0, job_id)
            pipe.zadd(
                self._pending_key(job.queue),
                {job_id: self._score(job, time.time())},
            )
            pipe.execute()
        except BackendUnavailableError:
            raise
        except Exception as exc:
            raise self._wrap(exc, "REQUEUE") from exc
        return True

    def purge(self, queue: str) -> int:
        try:
            jobs = self._client.hgetall(self._jobs_key()) or {}
            ids = [
                job_id
                for job_id, raw in jobs.items()
                if Job.from_dict(json.loads(raw)).queue == queue
            ]
            pipe = self._client.pipeline()
            if ids:
                pipe.hdel(self._jobs_key(), *ids)
            pipe.delete(self._pending_key(queue))
            pipe.delete(self._dlq_key(queue))
            pipe.delete(self._running_key(queue))
            pipe.delete(self._stats_key(queue))
            pipe.execute()
        except BackendUnavailableError:
            raise
        except Exception as exc:
            raise self._wrap(exc, "PURGE") from exc
        return len(ids)

    def sweep_expired_leases(self) -> int:
        total = 0
        for queue in self.list_queues():
            total += self.sweep_expired_leases_for(queue)
        return total

    def oldest_pending_age_seconds(self, queue: str) -> float | None:
        try:
            ids = self._client.zrange(
                self._pending_key(queue), 0, 0
            ) or []
        except Exception as exc:
            raise self._wrap(exc, "AGE") from exc
        if not ids:
            return None
        job = self.get(ids[0])
        if job is None:
            return None
        try:
            return max(time.time() - _parse_iso(job.created_at), 0.0)
        except ValueError:
            return None

    def sweep_expired_leases_for(self, queue: str) -> int:
        try:
            running = self._client.hgetall(self._running_key(queue)) or {}
        except Exception as exc:
            raise self._wrap(exc, "SWEEP") from exc
        now = time.time()
        expired = [
            job_id
            for job_id, deadline in running.items()
            if float(deadline) <= now
        ]
        if not expired:
            return 0
        try:
            pipe = self._client.pipeline()
            for job_id in expired:
                job = self.get(job_id)
                pipe.hdel(self._running_key(queue), job_id)
                if job is None:
                    continue
                job.status = (
                    JobStatus.RETRYING if job.attempts else JobStatus.PENDING
                )
                job.touch()
                pipe.hset(
                    self._jobs_key(), job_id, json.dumps(job.to_dict())
                )
                pipe.zadd(
                    self._pending_key(queue),
                    {job_id: self._score(job, now)},
                )
            pipe.execute()
        except BackendUnavailableError:
            raise
        except Exception as exc:
            raise self._wrap(exc, "SWEEP") from exc
        return len(expired)

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except Exception:
            return False


__all__ = [
    "DEQUEUE_LUA",
    "IDEMPOTENCY_TTL_SECONDS",
    "MemoryQueueBackend",
    "QueueBackend",
    "QueueDepths",
    "QueueError",
    "RedisQueueBackend",
    "retry_delay_seconds",
]
