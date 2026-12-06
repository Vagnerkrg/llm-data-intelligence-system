"""Tests for the cache backends (V1.32 #158)."""

from __future__ import annotations

import time

import pytest

from src.cache.backends import (
    BackendUnavailableError,
    MemoryCacheBackend,
    RedisCacheBackend,
    _redact_redis_url,
)
from tests.test_queue.fake_redis import FakeRedis


def test_memory_set_get_round_trip() -> None:
    backend = MemoryCacheBackend()
    assert backend.get("k") is None
    backend.set("k", b"v")
    assert backend.get("k") == b"v"
    assert backend.exists("k") is True
    assert backend.delete("k") is True
    assert backend.get("k") is None
    assert backend.delete("k") is False


def test_memory_ttl_expires() -> None:
    backend = MemoryCacheBackend()
    backend.set("k", b"v", ttl_seconds=0.05)
    assert backend.get("k") == b"v"
    time.sleep(0.08)
    assert backend.get("k") is None
    assert backend.stats().misses == 1


def test_memory_lru_evicts_oldest() -> None:
    backend = MemoryCacheBackend(max_entries=2)
    backend.set("a", b"1")
    backend.set("b", b"2")
    backend.get("a")  # touch a: b becomes the LRU entry
    backend.set("c", b"3")
    assert backend.get("b") is None
    assert backend.get("a") == b"1"
    assert backend.get("c") == b"3"
    assert backend.stats().evictions == 1


def test_memory_set_if_absent_is_atomic() -> None:
    backend = MemoryCacheBackend()
    assert backend.set_if_absent("k", b"1") is True
    assert backend.set_if_absent("k", b"2") is False
    assert backend.get("k") == b"1"


def test_memory_delete_by_prefix_and_clear() -> None:
    backend = MemoryCacheBackend()
    backend.set("ns:a", b"1")
    backend.set("ns:b", b"2")
    backend.set("other:c", b"3")
    assert backend.delete_by_prefix("ns:") == 2
    assert backend.get("other:c") == b"3"
    backend.clear()
    assert backend.get("other:c") is None
    assert backend.stats().entries == 0


def test_memory_stats_hit_rate() -> None:
    backend = MemoryCacheBackend()
    backend.set("k", b"v")
    backend.get("k")
    backend.get("missing")
    stats = backend.stats().as_dict()
    assert stats["hits"] == 1
    assert stats["misses"] == 1
    assert stats["hit_rate"] == 0.5


def test_memory_rejects_bad_max_entries() -> None:
    with pytest.raises(ValueError):
        MemoryCacheBackend(max_entries=0)


def test_redis_backend_round_trip_with_fake_client() -> None:
    backend = RedisCacheBackend(
        "redis://localhost:6379/0", client=FakeRedis()
    )
    assert backend.ping() is True
    assert backend.get("k") is None
    backend.set("k", b"v")
    assert backend.get("k") == b"v"
    assert backend.exists("k") is True
    assert backend.set_if_absent("k", b"other") is False
    assert backend.get("k") == b"v"
    assert backend.delete("k") is True
    assert backend.get("k") is None


def test_redis_backend_scopes_keys_and_clear() -> None:
    fake = FakeRedis()
    backend = RedisCacheBackend(
        "redis://localhost:6379/0", key_prefix="llm", client=fake
    )
    backend.set("a", b"1")
    backend.set("b", b"2")
    assert fake.get("llm:a") == "1"
    assert backend.delete_by_prefix("a") == 1
    backend.clear()
    assert backend.get("b") is None
    # clear() never flushes foreign keys
    fake.set("foreign:x", "keep")
    backend.clear()
    assert fake.get("foreign:x") == "keep"


def test_redis_backend_requires_a_url() -> None:
    with pytest.raises(ValueError):
        RedisCacheBackend("", client=FakeRedis())


def test_redis_backend_unreachable_raises() -> None:
    class DeadClient:
        def ping(self):
            raise ConnectionError("refused")

    with pytest.raises(BackendUnavailableError):
        RedisCacheBackend("redis://localhost:6379/0", client=DeadClient())


def test_redis_url_password_is_masked() -> None:
    assert (
        _redact_redis_url("redis://:s3cret@localhost:6379/0")
        == "redis://***@localhost:6379/0"
    )
    assert (
        _redact_redis_url("redis://localhost:6379/0")
        == "redis://localhost:6379/0"
    )
