"""Backpressure: refuse (or wait) instead of growing a queue forever.

V1.32 (#158) — Cloud Managed Cache, Queue & Asynchronous Processing.

When producers outrun workers, an unbounded queue eventually exhausts
memory (local backend) or Redis (container backend) and takes the
whole process down with it. Backpressure caps the depth per queue:
past the cap, enqueue is refused with :class:`BackpressureError`
(the API maps it to 429) or waits for room up to a timeout. The cap
is a configuration value (``LLM_QUEUE_MAX_DEPTH``), not a guess in
code — and the refusal is explicit, never a silently dropped job.
"""

from __future__ import annotations

import time

from src.queue.backends import QueueBackend
from src.queue.jobs import Job


class BackpressureError(RuntimeError):
    """The queue is full; the producer must slow down or retry later."""

    def __init__(self, queue: str, depth: int, max_depth: int) -> None:
        super().__init__(
            f"queue {queue!r} is full (depth {depth} >= max {max_depth})"
        )
        self.queue = queue
        self.depth = depth
        self.max_depth = max_depth


class BackpressurePolicy:
    """Depth cap plus the policy to apply past it."""

    def __init__(
        self,
        max_depth: int = 1000,
        *,
        mode: str = "reject",
        wait_timeout_seconds: float = 5.0,
    ) -> None:
        if max_depth < 1:
            raise ValueError("max_depth must be positive")
        if mode not in ("reject", "wait"):
            raise ValueError("mode must be 'reject' or 'wait'")
        self.max_depth = max_depth
        self.mode = mode
        self.wait_timeout_seconds = wait_timeout_seconds

    def check(self, depth: int, queue: str) -> None:
        """Raise :class:`BackpressureError` when ``depth`` is at the cap."""
        if depth >= self.max_depth:
            raise BackpressureError(queue, depth, self.max_depth)


def enqueue_with_backpressure(
    backend: QueueBackend,
    job: Job,
    policy: BackpressurePolicy,
) -> str:
    """Enqueue ``job`` respecting ``policy``.

    In ``reject`` mode a full queue raises immediately. In ``wait``
    mode the call polls the depth until there is room or the timeout
    expires (and then raises). The job itself is never dropped.
    """
    deadline = time.monotonic() + policy.wait_timeout_seconds
    while True:
        depth = backend.depth(job.queue)
        current = depth.pending + depth.retrying + depth.running
        try:
            policy.check(current, job.queue)
            return backend.enqueue(job)
        except BackpressureError:
            if policy.mode == "reject":
                raise
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


__all__ = ["BackpressureError", "BackpressurePolicy", "enqueue_with_backpressure"]
