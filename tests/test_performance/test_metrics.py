"""Tests for the performance metrics (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.metrics import (
    ResourceMeter,
    Sample,
    compute_run_metrics,
    latency_stats,
    percentile,
    stage_latency_stats,
)


def test_percentile_nearest_rank() -> None:
    values = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert percentile(values, 0.50) == 30.0
    assert percentile(values, 0.95) == 50.0
    assert percentile(values, 0.0) == 10.0
    assert percentile(values, 1.0) == 50.0


def test_percentile_empty() -> None:
    assert percentile([], 0.95) == 0.0


def test_latency_stats_excludes_errors() -> None:
    samples = [
        Sample(duration_ms=10.0),
        Sample(duration_ms=20.0),
        Sample(duration_ms=0.0, status="error", error="boom"),
    ]
    stats = latency_stats(samples)
    assert stats.count == 2
    assert stats.mean_ms == 15.0
    assert stats.p95_ms == 20.0


def test_latency_stats_empty() -> None:
    stats = latency_stats([])
    assert stats.count == 0
    assert stats.p95_ms == 0.0
    assert stats.mean_ms == 0.0


def test_stage_latency_stats_only_present_stages() -> None:
    samples = [
        Sample(
            duration_ms=100.0,
            stage_durations_ms={"database": 60.0, "provider": 30.0},
        ),
        Sample(
            duration_ms=120.0,
            stage_durations_ms={"database": 70.0, "provider": 40.0},
        ),
    ]
    stages = stage_latency_stats(samples)
    assert set(stages) == {"database", "provider"}
    assert stages["database"].p95_ms == 70.0
    assert stages["provider"].mean_ms == 35.0


def test_compute_run_metrics_throughput_and_error_rate() -> None:
    samples = [Sample(duration_ms=10.0) for _ in range(9)]
    samples.append(Sample(duration_ms=0.0, status="error", error="boom"))
    metrics = compute_run_metrics(
        samples, duration_seconds=5.0, concurrent_executions=2
    )
    assert metrics.requests == 10
    assert metrics.errors == 1
    assert metrics.error_rate == pytest.approx(0.1)
    assert metrics.throughput_rps == pytest.approx(2.0)
    assert metrics.concurrent_executions == 2


def test_compute_run_metrics_no_samples() -> None:
    metrics = compute_run_metrics([], duration_seconds=10.0, concurrent_executions=1)
    assert metrics.requests == 0
    assert metrics.error_rate == 0.0
    assert metrics.throughput_rps == 0.0
    assert metrics.latency.count == 0


def test_compute_run_metrics_zero_duration() -> None:
    metrics = compute_run_metrics(
        [Sample(duration_ms=5.0)],
        duration_seconds=0.0,
        concurrent_executions=1,
    )
    assert metrics.throughput_rps == 0.0


def test_resource_meter_snapshot_shape() -> None:
    meter = ResourceMeter()
    snapshot = meter.snapshot()
    assert snapshot.cpu_percent >= 0.0
    assert snapshot.memory_mb > 0.0
    assert snapshot.memory_percent >= 0.0
    assert snapshot.timestamp > 0
