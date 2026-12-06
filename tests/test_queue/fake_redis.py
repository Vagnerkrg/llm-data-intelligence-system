"""In-memory fake of the ``redis-py`` client used by the backends.

Only the commands the backends use are implemented (strings, hashes,
sorted sets, lists, pipelines and the dequeue Lua script). TTLs are
honoured with lazy expiry so TTL tests stay deterministic without a
real server. The real-server path is covered by the integration test
in ``test_redis_queue.py``, which skips when no Redis answers.
"""

from __future__ import annotations

import time


class FakePipeline:
    """Collect commands, apply them on ``execute()``."""

    def __init__(self, client: "FakeRedis") -> None:
        self._client = client
        self._ops: list[tuple] = []

    def _record(self, name: str, *args, **kwargs):
        self._ops.append((name, args, kwargs))
        return self

    def hset(self, *args, **kwargs):
        return self._record("hset", *args, **kwargs)

    def hdel(self, *args, **kwargs):
        return self._record("hdel", *args, **kwargs)

    def hincrby(self, *args, **kwargs):
        return self._record("hincrby", *args, **kwargs)

    def zadd(self, *args, **kwargs):
        return self._record("zadd", *args, **kwargs)

    def lpush(self, *args, **kwargs):
        return self._record("lpush", *args, **kwargs)

    def lrem(self, *args, **kwargs):
        return self._record("lrem", *args, **kwargs)

    def delete(self, *args, **kwargs):
        return self._record("delete", *args, **kwargs)

    def execute(self):
        results = []
        for name, args, kwargs in self._ops:
            results.append(getattr(self._client, name)(*args, **kwargs))
        self._ops.clear()
        return results


class FakeRedis:
    """Minimal Redis: strings, hashes, zsets, lists, scan, eval."""

    def __init__(self) -> None:
        self._strings: dict[str, tuple[str, float | None]] = {}
        self._hashes: dict[str, dict[str, str]] = {}
        self._zsets: dict[str, dict[str, float]] = {}
        self._lists: dict[str, list[str]] = {}
        self.ping_calls = 0

    # -- lifecycle -------------------------------------------------------

    def ping(self) -> bool:
        self.ping_calls += 1
        return True

    def _expire_strings(self) -> None:
        now = time.time()
        dead = [
            key
            for key, (_, expires) in self._strings.items()
            if expires is not None and now >= expires
        ]
        for key in dead:
            del self._strings[key]

    # -- strings ---------------------------------------------------------

    def get(self, key: str):
        self._expire_strings()
        entry = self._strings.get(key)
        return entry[0] if entry else None

    def set(self, key, value, ex=None, nx=False):
        self._expire_strings()
        if nx and key in self._strings:
            return None
        self._strings[key] = (
            value if isinstance(value, str) else value.decode(),
            time.time() + ex if ex else None,
        )
        return True

    def exists(self, key: str) -> int:
        self._expire_strings()
        return 1 if key in self._strings else 0

    def delete(self, *keys: str) -> int:
        removed = 0
        for key in keys:
            if key in self._strings:
                del self._strings[key]
                removed += 1
            if key in self._hashes:
                del self._hashes[key]
                removed += 1
            if key in self._zsets:
                del self._zsets[key]
                removed += 1
            if key in self._lists:
                del self._lists[key]
                removed += 1
        return removed

    def scan_iter(self, match: str):
        import fnmatch

        keys = (
            list(self._strings)
            + list(self._hashes)
            + list(self._zsets)
            + list(self._lists)
        )
        return [k for k in keys if fnmatch.fnmatchcase(k, match)]

    # -- hashes ----------------------------------------------------------

    def hset(self, key, field, value=None, mapping=None) -> int:
        store = self._hashes.setdefault(key, {})
        if mapping:
            added = sum(1 for f in mapping if f not in store)
            store.update(mapping)
            return added
        added = 0 if field in store else 1
        store[field] = value
        return added

    def hget(self, key, field):
        return self._hashes.get(key, {}).get(field)

    def hgetall(self, key):
        return dict(self._hashes.get(key, {}))

    def hdel(self, key, *fields) -> int:
        store = self._hashes.get(key, {})
        removed = sum(1 for f in fields if store.pop(f, None) is not None)
        return removed

    def hlen(self, key) -> int:
        return len(self._hashes.get(key, {}))

    def hincrby(self, key, field, amount) -> int:
        store = self._hashes.setdefault(key, {})
        store[field] = str(int(store.get(field, "0")) + amount)
        return int(store[field])

    # -- sorted sets ------------------------------------------------------

    def zadd(self, key, mapping) -> int:
        store = self._zsets.setdefault(key, {})
        added = 0
        for member, score in mapping.items():
            if member not in store:
                added += 1
            store[member] = float(score)
        return added

    def zrange(self, key, start, stop):
        members = sorted(
            self._zsets.get(key, {}).items(), key=lambda item: item[1]
        )
        return [m for m, _ in members[start : stop + 1 if stop >= 0 else None]]

    def zrangebyscore(self, key, min_score, max_score, start=None, num=None):
        lo = float("-inf") if min_score == "-inf" else float(min_score)
        hi = float("inf") if max_score == "+inf" else float(max_score)
        members = sorted(
            ((m, s) for m, s in self._zsets.get(key, {}).items() if lo <= s <= hi),
            key=lambda item: item[1],
        )
        if start is not None:
            members = members[start : start + num if num is not None else None]
        return [m for m, _ in members]

    def zrem(self, key, *members) -> int:
        store = self._zsets.get(key, {})
        removed = sum(1 for m in members if store.pop(m, None) is not None)
        return removed

    def zcard(self, key) -> int:
        return len(self._zsets.get(key, {}))

    def zpopmin(self, key, count=1):
        store = self._zsets.get(key, {})
        members = sorted(store.items(), key=lambda item: item[1])[:count]
        for member, _ in members:
            del store[member]
        return members

    # -- lists -----------------------------------------------------------

    def lpush(self, key, *values) -> int:
        store = self._lists.setdefault(key, [])
        for value in values:
            store.insert(0, value)
        return len(store)

    def lrange(self, key, start, stop):
        items = self._lists.get(key, [])
        return items[start : stop + 1 if stop >= 0 else None]

    def lrem(self, key, count, value) -> int:
        store = self._lists.get(key, [])
        removed = 0
        kept = []
        for item in store:
            if item == value and (count == 0 or removed < abs(count)):
                removed += 1
            else:
                kept.append(item)
        self._lists[key] = kept
        return removed

    def llen(self, key) -> int:
        return len(self._lists.get(key, []))

    # -- pipeline / scripting --------------------------------------------

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)

    def eval(self, script, numkeys, *keys_and_args):
        from src.queue.backends import DEQUEUE_LUA

        if script != DEQUEUE_LUA:
            raise NotImplementedError("fake only implements DEQUEUE_LUA")
        pending_key, jobs_key, running_key = keys_and_args[:3]
        now = float(keys_and_args[3])
        deadline = float(keys_and_args[4])
        ready = self.zrangebyscore(pending_key, "-inf", now, start=0, num=1)
        if not ready:
            return None
        job_id = ready[0]
        self.zrem(pending_key, job_id)
        self.hset(running_key, job_id, str(deadline))
        return self.hget(jobs_key, job_id)


__all__ = ["FakePipeline", "FakeRedis"]
