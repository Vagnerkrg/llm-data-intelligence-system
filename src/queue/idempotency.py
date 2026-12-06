"""Idempotency: the same logical job is never enqueued twice.

V1.32 (#158) — Cloud Managed Cache, Queue & Asynchronous Processing.

A producer that retries its request (a timeout, a load-balancer
retry, a double click) must not create a duplicate job. The producer
attaches an ``idempotency_key`` to the job; the store claims the key
once, and a second enqueue with the same key returns the first
job's id instead of creating a copy. Claims expire after
``IDEMPOTENCY_TTL_SECONDS`` (24h) — after that, the same key is a
new job, not a replay.

The store is backed by the cache backend (memory or Redis), so
claims survive a worker restart when the deployment runs Redis.
"""

from __future__ import annotations

from src.cache.backends import CacheBackend
from src.cache.cache import Cache
from src.queue.backends import IDEMPOTENCY_TTL_SECONDS


class IdempotencyStore:
    """Claim-once store for idempotency keys, over a cache backend."""

    def __init__(
        self,
        backend: CacheBackend | None = None,
        *,
        namespace: str = "idem",
        ttl_seconds: int = IDEMPOTENCY_TTL_SECONDS,
    ) -> None:
        self.cache = Cache(backend, namespace=namespace)
        self.ttl_seconds = ttl_seconds

    def claim(self, key: str, job_id: str) -> bool:
        """Claim ``key`` for ``job_id``. True when this call claimed it."""
        return self.cache.set_if_absent(
            key, job_id, ttl_seconds=self.ttl_seconds
        )

    def lookup(self, key: str) -> str | None:
        """Return the job id claimed for ``key``, or None."""
        value = self.cache.get(key)
        return value if isinstance(value, str) else None

    def release(self, key: str) -> bool:
        """Drop the claim for ``key`` (used when a job is purged)."""
        return self.cache.delete(key)


__all__ = ["IDEMPOTENCY_TTL_SECONDS", "IdempotencyStore"]
