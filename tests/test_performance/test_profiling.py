"""Tests for stage profiling (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.profiling import (
    StageProfiler,
    dominant_stage,
    merge_stage_durations,
)


def test_profiler_records_and_aggregates() -> None:
    profiler = StageProfiler()
    profiler.record("database", 60.0)
    profiler.record("database", 80.0)
    profiler.record("provider", 20.0)
    profiles = profiler.profile()
    assert profiles[0].stage == "database"
    assert profiles[0].count == 2
    assert profiles[0].total_ms == 140.0
    assert profiles[0].p50_ms == 60.0  # nearest-rank p50 of [60, 80]
    assert profiles[0].p95_ms == 80.0
    assert profiles[0].share_percent == pytest.approx(140.0 / 160.0 * 100)
    assert profiles[1].stage == "provider"


def test_profiler_stage_context_manager() -> None:
    profiler = StageProfiler()
    with profiler.stage("api"):
        pass
    assert profiler.profile()[0].stage == "api"
    assert profiler.profile()[0].count == 1
    assert profiler.profile()[0].total_ms >= 0.0


def test_profiler_records_duration_on_exception() -> None:
    profiler = StageProfiler()
    with pytest.raises(RuntimeError):
        with profiler.stage("tools"):
            raise RuntimeError("boom")
    assert profiler.profile()[0].stage == "tools"
    assert profiler.profile()[0].count == 1


def test_profiler_decorator() -> None:
    profiler = StageProfiler()

    @profiler.decorate("retrieval")
    def _work() -> str:
        return "done"

    assert _work() == "done"
    assert profiler.profile()[0].stage == "retrieval"


def test_profiler_rejects_negative_duration() -> None:
    profiler = StageProfiler()
    with pytest.raises(ValueError):
        profiler.record("api", -1.0)


def test_merge_stage_durations() -> None:
    merged = merge_stage_durations(
        [{"database": 10.0, "provider": 5.0}, {"database": 20.0}]
    )
    assert merged == {"database": 30.0, "provider": 5.0}


def test_dominant_stage() -> None:
    assert dominant_stage({"a": 10.0, "b": 30.0}) == "b"
    assert dominant_stage({}) is None
