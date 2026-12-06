"""Tests for the Cache facade and the cache/queue config (V1.32 #158)."""

from __future__ import annotations

import pytest

from src.cache.backends import MemoryCacheBackend
from src.cache.cache import Cache, CacheError
from src.cache.config import CacheConfig, QueueConfig


def test_facade_json_round_trip_and_namespaces() -> None:
    cache = Cache(MemoryCacheBackend(), namespace="app")
    cache.set("user:1", {"name": "ada", "tags": ["a", "b"]})
    assert cache.get("user:1") == {"name": "ada", "tags": ["a", "b"]}
    other = Cache(cache.backend, namespace="other")
    assert other.get("user:1") is None


def test_facade_get_or_compute_caches() -> None:
    cache = Cache(MemoryCacheBackend(), namespace="app")
    calls = []
    value = cache.get_or_compute("k", lambda: calls.append(1) or {"n": 1})
    assert value == {"n": 1}
    assert cache.get_or_compute("k", lambda: {"n": 2}) == {"n": 1}
    assert len(calls) == 1


def test_facade_rejects_bad_keys_and_values() -> None:
    cache = Cache(MemoryCacheBackend(), namespace="app")
    with pytest.raises(CacheError):
        cache.get("")
    with pytest.raises(CacheError):
        cache.set("has space", 1)
    with pytest.raises(CacheError):
        cache.set("k", object())
    with pytest.raises(CacheError):
        cache.set("k", 1, ttl_seconds=0)


def test_facade_invalidate_prefix_and_stats() -> None:
    cache = Cache(MemoryCacheBackend(), namespace="app")
    cache.set("a:1", 1)
    cache.set("a:2", 2)
    cache.set("b:1", 3)
    assert cache.invalidate_prefix("a:") == 2
    assert cache.get("b:1") == 3
    stats = cache.stats()
    assert stats["backend"] == "memory"
    assert stats["namespace"] == "app"
    assert stats["hits"] >= 1


def test_facade_set_if_absent_and_bytes() -> None:
    cache = Cache(MemoryCacheBackend(), namespace="app")
    assert cache.set_if_absent("k", "v") is True
    assert cache.set_if_absent("k", "other") is False
    cache.set_bytes("raw", b"\x00\x01")
    assert cache.get_bytes("raw") == b"\x00\x01"


def test_cache_config_validation() -> None:
    assert CacheConfig().validate() == []
    assert CacheConfig(backend="bogus").validate() != []
    assert CacheConfig(backend="redis", redis_url="").validate() != []
    assert CacheConfig(default_ttl_seconds=0).validate() != []
    assert CacheConfig(max_entries=0).validate() != []


def test_queue_config_validation() -> None:
    assert QueueConfig().validate() == []
    assert QueueConfig(backend="bogus").validate() != []
    assert QueueConfig(worker_count=0).validate() != []
    assert QueueConfig(max_depth=0).validate() != []
    assert QueueConfig(default_max_retries=-1).validate() != []
