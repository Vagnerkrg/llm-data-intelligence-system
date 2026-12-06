"""Cache backends for the V1.32 cloud track (issue #158).

Two backends share one contract:

- :class:`MemoryCacheBackend` — in-process, LRU, TTL-aware. The default:
  the platform works with zero extra infrastructure.
- :class:`RedisCacheBackend` — Redis over ``redis-py`` (imported lazily,
  so importing this module never requires the package). Used when the
  deployment runs the local Redis container from ``docker-compose.yml``.

A backend never invents data: a miss returns ``None`` and a backend
that cannot be reached raises :class:`BackendUnavailableError` instead
of silently degrading.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field


class BackendUnavailableError(RuntimeError):
    """The configured cache backend cannot be reached."""

    def __init__(self, message: str, *, backend: str = "redis") -> None:
        super().__init__(message)
        self.backend = backend


@dataclass
class CacheStats:
    """Counters for one cache backend (cumulative for the process)."""

    hits: int = 0
    misses: int = 0
    sets: int = 0
    deletes: int = 0
    evictions: int = 0
    entries: int = 0

    def as_dict(self) -> dict[str, int | float]:
        total = self.hits + self.misses
        hit_rate = (self.hits / total) if total else 0.0
        return {
            "hits": self.hits,
            "misses": self.misses,
            "sets": self.sets,
            "deletes": self.deletes,
            "evictions": self.evictions,
            "entries": self.entries,
            "hit_rate": round(hit_rate, 4),
        }


class CacheBackend:
    """Contract every cache backend implements.

    Keys are opaque strings (the :class:`Cache` facade builds them with
    a namespace prefix). Values are raw bytes; serialisation lives in
    the facade, not here.
    """

    backend_name = "base"

    def get(self, key: str) -> bytes | None:
        raise NotImplementedError

    def set(
        self, key: str, value: bytes, *, ttl_seconds: int | None = None
    ) -> None:
        raise NotImplementedError

    def set_if_absent(
        self, key: str, value: bytes, *, ttl_seconds: int | None = None
    ) -> bool:
        """Store ``value`` only when ``key`` is absent. True when stored."""
        raise NotImplementedError

    def delete(self, key: str) -> bool:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def delete_by_prefix(self, prefix: str) -> int:
        """Delete every key starting with ``prefix``; return the count."""
        raise NotImplementedError

    def clear(self) -> None:
        """Delete every key owned by this backend's namespace."""
        raise NotImplementedError

    def stats(self) -> CacheStats:
        raise NotImplementedError

    def ping(self) -> bool:
        """True when the backend answers. Memory backends always do."""
        return True


@dataclass
class _MemoryEntry:
    value: bytes
    expires_at: float | None = None

    def expired(self, now: float) -> bool:
        return self.expires_at is not None and now >= self.expires_at


class MemoryCacheBackend(CacheBackend):
    """In-process LRU cache with TTL support.

    Bounded by ``max_entries``: when the bound is reached the
    least-recently-used live entry is evicted and counted. Expired
    entries are removed lazily on access and counted as misses, never
    returned. All operations are guarded by one lock, so the backend
    is safe to share between worker threads.
    """

    backend_name = "memory"

    def __init__(self, *, max_entries: int = 1000) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be positive")
        self.max_entries = max_entries
        self._entries: OrderedDict[str, _MemoryEntry] = OrderedDict()
        self._lock = threading.Lock()
        self._stats = CacheStats()

    def get(self, key: str) -> bytes | None:
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._stats.misses += 1
                return None
            if entry.expired(now):
                del self._entries[key]
                self._stats.misses += 1
                self._stats.entries = len(self._entries)
                return None
            self._entries.move_to_end(key)
            self._stats.hits += 1
            return entry.value

    def set(
        self, key: str, value: bytes, *, ttl_seconds: int | None = None
    ) -> None:
        now = time.monotonic()
        expires_at = (
            now + ttl_seconds if ttl_seconds is not None else None
        )
        with self._lock:
            if key in self._entries:
                del self._entries[key]
            self._entries[key] = _MemoryEntry(
                value=value, expires_at=expires_at
            )
            self._stats.sets += 1
            self._evict_locked()
            self._stats.entries = len(self._entries)

    def set_if_absent(
        self, key: str, value: bytes, *, ttl_seconds: int | None = None
    ) -> bool:
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and not entry.expired(now):
                return False
            if entry is not None:
                del self._entries[key]
            expires_at = (
                now + ttl_seconds if ttl_seconds is not None else None
            )
            self._entries[key] = _MemoryEntry(
                value=value, expires_at=expires_at
            )
            self._stats.sets += 1
            self._evict_locked()
            self._stats.entries = len(self._entries)
            return True

    def delete(self, key: str) -> bool:
        with self._lock:
            if key in self._entries:
                del self._entries[key]
                self._stats.deletes += 1
                self._stats.entries = len(self._entries)
                return True
            return False

    def exists(self, key: str) -> bool:
        return self.get(key) is not None

    def delete_by_prefix(self, prefix: str) -> int:
        with self._lock:
            keys = [k for k in self._entries if k.startswith(prefix)]
            for key in keys:
                del self._entries[key]
            self._stats.deletes += len(keys)
            self._stats.entries = len(self._entries)
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._stats.deletes += len(self._entries)
            self._entries.clear()
            self._stats.entries = 0

    def stats(self) -> CacheStats:
        with self._lock:
            snapshot = CacheStats(
                hits=self._stats.hits,
                misses=self._stats.misses,
                sets=self._stats.sets,
                deletes=self._stats.deletes,
                evictions=self._stats.evictions,
                entries=len(self._entries),
            )
        return snapshot

    def _evict_locked(self) -> None:
        """Drop LRU entries while over the bound (caller holds the lock)."""
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
            self._stats.evictions += 1


class RedisCacheBackend(CacheBackend):
    """Redis-backed cache.

    The ``redis`` package is imported lazily, so environments without
    it can still import this module — constructing the backend raises
    a clear error instead. ``key_prefix`` scopes every key, so several
    deployments can share one Redis without colliding, and ``clear()``
    only deletes this backend's own keys (never ``FLUSHDB``/``FLUSHALL``).

    The client is created with short socket timeouts and the
    constructor pings the server: a deployment that points at a Redis
    that is not there fails fast at startup instead of failing every
    request later.
    """

    backend_name = "redis"

    def __init__(
        self,
        url: str,
        *,
        key_prefix: str = "llm",
        socket_timeout_seconds: float = 2.0,
        client=None,
    ) -> None:
        if not url:
            raise ValueError("a Redis URL is required for the redis backend")
        self.url = url
        self.key_prefix = key_prefix
        self._stats = CacheStats()
        if client is not None:
            # Injected client (tests): the caller owns its lifecycle.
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
                    socket_connect_timeout=socket_timeout_seconds,
                    socket_timeout=socket_timeout_seconds,
                    decode_responses=False,
                )
            except Exception as exc:
                raise BackendUnavailableError(
                    f"cannot create Redis client for {self._safe_url()}: {exc}",
                    backend="redis",
                ) from exc
        try:
            self._client.ping()
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis at {self._safe_url()} is unreachable: {exc}",
                backend="redis",
            ) from exc

    def _safe_url(self) -> str:
        """The Redis URL with any password masked (never logged raw)."""
        return _redact_redis_url(self.url)

    def _namespaced(self, key: str) -> str:
        return f"{self.key_prefix}:{key}"

    def get(self, key: str) -> bytes | None:
        try:
            value = self._client.get(self._namespaced(key))
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis GET failed at {self._safe_url()}: {exc}",
                backend="redis",
            ) from exc
        if value is None:
            self._stats.misses += 1
            return None
        self._stats.hits += 1
        # The client may return str (decode_responses=True) or bytes;
        # the contract is always bytes.
        if isinstance(value, str):
            return value.encode("utf-8")
        return value

    def set(
        self, key: str, value: bytes, *, ttl_seconds: int | None = None
    ) -> None:
        try:
            self._client.set(
                self._namespaced(key), value, ex=ttl_seconds
            )
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis SET failed at {self._safe_url()}: {exc}",
                backend="redis",
            ) from exc
        self._stats.sets += 1

    def set_if_absent(
        self, key: str, value: bytes, *, ttl_seconds: int | None = None
    ) -> bool:
        try:
            stored = self._client.set(
                self._namespaced(key), value, ex=ttl_seconds, nx=True
            )
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis SET NX failed at {self._safe_url()}: {exc}",
                backend="redis",
            ) from exc
        if stored:
            self._stats.sets += 1
        return bool(stored)

    def delete(self, key: str) -> bool:
        try:
            removed = self._client.delete(self._namespaced(key))
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis DEL failed at {self._safe_url()}: {exc}",
                backend="redis",
            ) from exc
        if removed:
            self._stats.deletes += 1
        return bool(removed)

    def exists(self, key: str) -> bool:
        try:
            return bool(self._client.exists(self._namespaced(key)))
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis EXISTS failed at {self._safe_url()}: {exc}",
                backend="redis",
            ) from exc

    def delete_by_prefix(self, prefix: str) -> int:
        try:
            keys = list(
                self._client.scan_iter(
                    match=f"{self.key_prefix}:{prefix}*"
                )
            )
            if not keys:
                return 0
            removed = self._client.delete(*keys)
        except Exception as exc:
            raise BackendUnavailableError(
                f"Redis SCAN/DEL failed at {self._safe_url()}: {exc}",
                backend="redis",
            ) from exc
        self._stats.deletes += int(removed)
        return int(removed)

    def clear(self) -> None:
        self.delete_by_prefix("")

    def stats(self) -> CacheStats:
        snapshot = CacheStats(
            hits=self._stats.hits,
            misses=self._stats.misses,
            sets=self._stats.sets,
            deletes=self._stats.deletes,
            evictions=self._stats.evictions,
            entries=self._redis_key_count(),
        )
        return snapshot

    def _redis_key_count(self) -> int:
        """Best-effort entry count; -1 when the server cannot answer."""
        try:
            return len(
                list(
                    self._client.scan_iter(match=f"{self.key_prefix}:*")
                )
            )
        except Exception:
            return -1

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except Exception:
            return False


def _redact_redis_url(url: str) -> str:
    """Mask the password in a Redis URL (``redis://:pass@host``)."""
    if "://" not in url:
        return url
    scheme, _, rest = url.partition("://")
    if "@" not in rest:
        return url
    _, _, hostpart = rest.partition("@")
    return f"{scheme}://***@{hostpart}"


__all__ = [
    "BackendUnavailableError",
    "CacheBackend",
    "CacheStats",
    "MemoryCacheBackend",
    "RedisCacheBackend",
]
