"""Cache facade: namespaced keys, JSON values, hit-rate accounting.

V1.32 (#158) — Cloud Managed Cache, Queue & Asynchronous Processing.

The facade is the only thing application code talks to. It builds
namespaced keys (``{namespace}:{key}``), serialises values as JSON
(plain values round-trip; raw bytes go through :meth:`Cache.get_bytes`
/:meth:`Cache.set_bytes`), and keeps the hit-rate counters that the
reports, the dashboard and the alerts read. The backend underneath is
interchangeable — memory by default, Redis when the deployment runs
the local Redis container.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from src.cache.backends import (
    BackendUnavailableError,
    CacheBackend,
    MemoryCacheBackend,
)

#: Keys are namespaced strings without whitespace or control characters.
MAX_KEY_LENGTH = 250


class CacheError(RuntimeError):
    """A cache operation failed (bad key, bad value, backend down)."""


def validate_cache_key(key: str) -> None:
    """Raise :class:`CacheError` when ``key`` is not a usable cache key."""
    if not isinstance(key, str) or not key:
        raise CacheError("cache key must be a non-empty string")
    if len(key) > MAX_KEY_LENGTH:
        raise CacheError(
            f"cache key is too long ({len(key)} > {MAX_KEY_LENGTH})"
        )
    if any(ord(char) < 0x20 or char.isspace() for char in key):
        raise CacheError("cache key must not contain whitespace")


def _encode_value(value: Any) -> bytes:
    try:
        return json.dumps(value, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise CacheError(
            "cache values must be JSON-serialisable "
            f"(got {type(value).__name__})"
        ) from exc


def _decode_value(raw: bytes) -> Any:
    return json.loads(raw.decode("utf-8"))


class Cache:
    """Namespaced cache over any :class:`CacheBackend`."""

    def __init__(
        self,
        backend: CacheBackend | None = None,
        *,
        namespace: str = "app",
        default_ttl_seconds: int | None = 300,
    ) -> None:
        validate_cache_key(namespace)
        self.backend = backend or MemoryCacheBackend()
        self.namespace = namespace
        self.default_ttl_seconds = default_ttl_seconds

    @property
    def backend_name(self) -> str:
        return self.backend.backend_name

    def _key(self, key: str) -> str:
        validate_cache_key(key)
        return f"{self.namespace}:{key}"

    def get(self, key: str, default: Any = None) -> Any:
        """Return the JSON value for ``key`` or ``default`` on a miss."""
        raw = self.backend.get(self._key(key))
        if raw is None:
            return default
        try:
            return _decode_value(raw)
        except (ValueError, UnicodeDecodeError) as exc:
            raise CacheError(
                f"cached value for {key!r} is not valid JSON"
            ) from exc

    def get_bytes(self, key: str) -> bytes | None:
        """Return the raw bytes for ``key`` or ``None`` on a miss."""
        return self.backend.get(self._key(key))

    def set(
        self,
        key: str,
        value: Any,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        """Store ``value`` (JSON) under ``key``."""
        if ttl_seconds is None:
            ttl_seconds = self.default_ttl_seconds
        if ttl_seconds is not None and ttl_seconds < 1:
            raise CacheError("ttl_seconds must be positive")
        self.backend.set(
            self._key(key), _encode_value(value), ttl_seconds=ttl_seconds
        )

    def set_bytes(
        self,
        key: str,
        value: bytes,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        if ttl_seconds is None:
            ttl_seconds = self.default_ttl_seconds
        if ttl_seconds is not None and ttl_seconds < 1:
            raise CacheError("ttl_seconds must be positive")
        self.backend.set(self._key(key), value, ttl_seconds=ttl_seconds)

    def set_if_absent(
        self,
        key: str,
        value: Any,
        *,
        ttl_seconds: int | None = None,
    ) -> bool:
        """Store ``value`` only when ``key`` is absent. True when stored."""
        if ttl_seconds is None:
            ttl_seconds = self.default_ttl_seconds
        return self.backend.set_if_absent(
            self._key(key), _encode_value(value), ttl_seconds=ttl_seconds
        )

    def delete(self, key: str) -> bool:
        return self.backend.delete(self._key(key))

    def exists(self, key: str) -> bool:
        return self.backend.exists(self._key(key))

    def invalidate_prefix(self, prefix: str) -> int:
        """Delete every key under ``prefix``; return how many were gone."""
        validate_cache_key(prefix)
        return self.backend.delete_by_prefix(f"{self.namespace}:{prefix}")

    def clear(self) -> None:
        """Delete every key in this cache's namespace."""
        self.backend.delete_by_prefix(f"{self.namespace}:")

    def get_or_compute(
        self,
        key: str,
        compute: Callable[[], Any],
        *,
        ttl_seconds: int | None = None,
    ) -> Any:
        """Return the cached value, computing and storing it on a miss."""
        sentinel = object()
        value = self.get(key, default=sentinel)
        if value is not sentinel:
            return value
        computed = compute()
        self.set(key, computed, ttl_seconds=ttl_seconds)
        return computed

    def stats(self) -> dict[str, int | float]:
        """Backend counters plus the cache identity (never key material)."""
        data = self.backend.stats().as_dict()
        data["backend"] = self.backend_name
        data["namespace"] = self.namespace
        return data

    def ping(self) -> bool:
        return self.backend.ping()


__all__ = [
    "BackendUnavailableError",
    "Cache",
    "CacheError",
    "MAX_KEY_LENGTH",
    "validate_cache_key",
]
