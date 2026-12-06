"""Stage profiling (V1.32 #151).

A lightweight, in-process profiler for the pipeline stages the
issue lists — API, Agent Runtime, Cognitive Pipeline, database,
retrieval and tools — plus the AI provider. It records wall-clock
durations with ``time.perf_counter`` and aggregates them per
stage (count, total, p50, p95, share of the total). It is
deliberately boring: no sampling, no threads, no external
dependency. A stage that raises still records its duration and
re-raises, so profiling never hides a failure.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Iterator, TypeVar

from src.performance.metrics import percentile

# Stage names used across the performance package (and in the
# dashboard). Targets report these keys in
# ``Sample.stage_durations_ms``.
STAGE_API = "api"
STAGE_AGENT_RUNTIME = "agent_runtime"
STAGE_COGNITIVE_PIPELINE = "cognitive_pipeline"
STAGE_DATABASE = "database"
STAGE_RETRIEVAL = "retrieval"
STAGE_TOOLS = "tools"
STAGE_PROVIDER = "provider"
STAGE_STORAGE = "storage"

KNOWN_STAGES = (
    STAGE_API,
    STAGE_AGENT_RUNTIME,
    STAGE_COGNITIVE_PIPELINE,
    STAGE_DATABASE,
    STAGE_RETRIEVAL,
    STAGE_TOOLS,
    STAGE_PROVIDER,
    STAGE_STORAGE,
)

T = TypeVar("T")


@dataclass
class StageProfile:
    """Aggregated timings of one stage."""

    stage: str
    count: int
    total_ms: float
    p50_ms: float
    p95_ms: float
    share_percent: float

    def to_dict(self) -> dict[str, float | int | str]:
        return {
            "stage": self.stage,
            "count": self.count,
            "total_ms": self.total_ms,
            "p50_ms": self.p50_ms,
            "p95_ms": self.p95_ms,
            "share_percent": self.share_percent,
        }


class StageProfiler:
    """Collects per-stage durations and aggregates them on demand."""

    def __init__(self) -> None:
        self._durations: dict[str, list[float]] = {}

    def record(self, stage: str, duration_ms: float) -> None:
        """Record one measured ``duration_ms`` for ``stage``."""
        if duration_ms < 0:
            raise ValueError("duration_ms must not be negative")
        self._durations.setdefault(stage, []).append(duration_ms)

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        """Time the enclosed block as stage ``name``."""
        start = time.perf_counter()
        try:
            yield
        finally:
            self.record(name, (time.perf_counter() - start) * 1000.0)

    def decorate(self, name: str) -> Callable[[Callable[..., T]], Callable[..., T]]:
        """Decorator version of :meth:`stage`."""

        def wrapper(func: Callable[..., T]) -> Callable[..., T]:
            def inner(*args: object, **kwargs: object) -> T:
                with self.stage(name):
                    return func(*args, **kwargs)

            return inner

        return wrapper

    def profile(self) -> list[StageProfile]:
        """Per-stage aggregates, ordered by total time descending."""
        total = sum(sum(durations) for durations in self._durations.values())
        profiles: list[StageProfile] = []
        for stage, durations in self._durations.items():
            stage_total = sum(durations)
            profiles.append(
                StageProfile(
                    stage=stage,
                    count=len(durations),
                    total_ms=stage_total,
                    p50_ms=percentile(durations, 0.50),
                    p95_ms=percentile(durations, 0.95),
                    share_percent=(stage_total / total * 100.0) if total > 0 else 0.0,
                )
            )
        profiles.sort(key=lambda item: item.total_ms, reverse=True)
        return profiles

    def to_dict(self) -> dict[str, object]:
        return {
            "stages": [item.to_dict() for item in self.profile()],
        }

    @property
    def stages(self) -> dict[str, list[float]]:
        """Raw recorded durations per stage (a copy)."""
        return {name: list(values) for name, values in self._durations.items()}


def merge_stage_durations(
    samples: list[dict[str, float]],
) -> dict[str, float]:
    """Sum stage durations across samples into one per-stage total."""
    totals: dict[str, float] = {}
    for sample in samples:
        for stage, duration in sample.items():
            totals[stage] = totals.get(stage, 0.0) + duration
    return totals


def dominant_stage(stage_totals: dict[str, float]) -> str | None:
    """Stage with the largest total time, or ``None`` when empty."""
    if not stage_totals:
        return None
    return max(stage_totals, key=lambda name: stage_totals[name])
