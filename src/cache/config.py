"""Cache & queue configuration (V1.32 #158).

The values come from the runtime configuration
(:mod:`src.config.runtime`): one backend choice per subsystem, one
Redis URL, and the sizing knobs. Defaults are the local, free ones —
in-memory backends and a single worker — so the platform runs with
zero extra infrastructure. Redis is only used when the deployment
asks for it and the local Redis container is up.

A Redis URL may carry a password (``redis://:pass@host``). It is
never reported in clear text: :func:`redact_redis_url` masks it, and
the runtime config report only records whether a URL is set.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.cache.backends import _redact_redis_url

#: Backends the platform can build. ``memory`` needs nothing;
#: ``redis`` needs the local Redis container (or any Redis) reachable.
CACHE_BACKEND_MEMORY = "memory"
CACHE_BACKEND_REDIS = "redis"
KNOWN_CACHE_BACKENDS = (CACHE_BACKEND_MEMORY, CACHE_BACKEND_REDIS)
KNOWN_QUEUE_BACKENDS = (CACHE_BACKEND_MEMORY, CACHE_BACKEND_REDIS)

DEFAULT_REDIS_URL = "redis://localhost:6379/0"
DEFAULT_CACHE_TTL_SECONDS = 300
DEFAULT_CACHE_MAX_ENTRIES = 1000
DEFAULT_WORKER_COUNT = 1
DEFAULT_QUEUE_MAX_DEPTH = 1000
DEFAULT_JOB_MAX_RETRIES = 3


@dataclass(frozen=True)
class CacheConfig:
    """Validated snapshot of the cache configuration."""

    backend: str = CACHE_BACKEND_MEMORY
    redis_url: str = DEFAULT_REDIS_URL
    default_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS
    max_entries: int = DEFAULT_CACHE_MAX_ENTRIES
    key_prefix: str = "llm"

    def validate(self) -> list[str]:
        violations: list[str] = []
        if self.backend not in KNOWN_CACHE_BACKENDS:
            violations.append(
                f"unknown cache backend {self.backend!r}; "
                f"expected one of {', '.join(KNOWN_CACHE_BACKENDS)}"
            )
        if self.backend == CACHE_BACKEND_REDIS and not self.redis_url:
            violations.append(
                "LLM_REDIS_URL is required when the cache backend is redis"
            )
        if self.default_ttl_seconds < 1:
            violations.append(
                "LLM_CACHE_DEFAULT_TTL_SECONDS must be positive, "
                f"got {self.default_ttl_seconds}"
            )
        if self.max_entries < 1:
            violations.append(
                "LLM_CACHE_MAX_ENTRIES must be positive, "
                f"got {self.max_entries}"
            )
        return violations


@dataclass(frozen=True)
class QueueConfig:
    """Validated snapshot of the queue/worker configuration."""

    backend: str = CACHE_BACKEND_MEMORY
    redis_url: str = DEFAULT_REDIS_URL
    worker_count: int = DEFAULT_WORKER_COUNT
    max_depth: int = DEFAULT_QUEUE_MAX_DEPTH
    default_max_retries: int = DEFAULT_JOB_MAX_RETRIES
    key_prefix: str = "llm"

    def validate(self) -> list[str]:
        violations: list[str] = []
        if self.backend not in KNOWN_QUEUE_BACKENDS:
            violations.append(
                f"unknown queue backend {self.backend!r}; "
                f"expected one of {', '.join(KNOWN_QUEUE_BACKENDS)}"
            )
        if self.backend == CACHE_BACKEND_REDIS and not self.redis_url:
            violations.append(
                "LLM_REDIS_URL is required when the queue backend is redis"
            )
        if self.worker_count < 1:
            violations.append(
                "LLM_WORKER_COUNT must be positive, "
                f"got {self.worker_count}"
            )
        if self.max_depth < 1:
            violations.append(
                "LLM_QUEUE_MAX_DEPTH must be positive, "
                f"got {self.max_depth}"
            )
        if self.default_max_retries < 0:
            violations.append(
                "LLM_JOB_MAX_RETRIES must be zero or positive, "
                f"got {self.default_max_retries}"
            )
        return violations


def redact_redis_url(url: str) -> str:
    """Mask the password in a Redis URL (safe to log and report)."""
    return _redact_redis_url(url)


__all__ = [
    "CACHE_BACKEND_MEMORY",
    "CACHE_BACKEND_REDIS",
    "DEFAULT_CACHE_MAX_ENTRIES",
    "DEFAULT_CACHE_TTL_SECONDS",
    "DEFAULT_JOB_MAX_RETRIES",
    "DEFAULT_QUEUE_MAX_DEPTH",
    "DEFAULT_REDIS_URL",
    "DEFAULT_WORKER_COUNT",
    "KNOWN_CACHE_BACKENDS",
    "KNOWN_QUEUE_BACKENDS",
    "CacheConfig",
    "QueueConfig",
    "redact_redis_url",
]
