"""Tests for bottleneck detection (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.bottlenecks import detect_bottlenecks
from src.performance.metrics import ResourceSnapshot
from tests.test_performance.conftest import make_run


def _with_resources(run, *, cpu: float, memory: float):
    resources = ResourceSnapshot(
        timestamp=0.0,
        cpu_percent=cpu,
        memory_mb=100.0,
        memory_percent=memory,
    )
    run.metrics = type(run.metrics)(
        requests=run.metrics.requests,
        errors=run.metrics.errors,
        error_rate=run.metrics.error_rate,
        throughput_rps=run.metrics.throughput_rps,
        duration_seconds=run.metrics.duration_seconds,
        concurrent_executions=run.metrics.concurrent_executions,
        latency=run.metrics.latency,
        stages=run.metrics.stages,
        resources_start=resources,
        resources_end=resources,
    )
    return run


def test_no_bottleneck_fast_run() -> None:
    run = make_run(durations=(10.0, 20.0, 30.0))
    assert detect_bottlenecks(run) == []


def test_database_bottleneck_dominant_stage() -> None:
    run = make_run(
        durations=(100.0, 100.0, 100.0),
        stages={"database": 90.0, "provider": 5.0},
    )
    findings = detect_bottlenecks(run)
    assert [item.kind for item in findings] == ["database"]
    assert findings[0].share_percent == pytest.approx(90.0 / 95.0 * 100)


def test_provider_bottleneck_dominant_stage() -> None:
    run = make_run(
        durations=(100.0, 100.0, 100.0),
        stages={"provider": 80.0, "database": 10.0},
    )
    kinds = [item.kind for item in detect_bottlenecks(run)]
    assert "provider" in kinds


def test_cpu_bottleneck_from_resources() -> None:
    run = _with_resources(make_run(durations=(10.0, 20.0, 30.0)), cpu=95.0, memory=10.0)
    findings = detect_bottlenecks(run)
    assert findings[0].kind == "cpu"
    assert findings[0].severity == "high"


def test_network_bottleneck_from_connection_errors() -> None:
    run = make_run(durations=(10.0, 20.0), errors=1)
    run.samples[-1] = type(run.samples[-1])(
        duration_ms=0.0,
        status="error",
        error="ConnectionResetError: reset by peer",
    )
    findings = detect_bottlenecks(run)
    assert any(item.kind == "network" for item in findings)


def test_queue_bottleneck_needs_depth_reading() -> None:
    run = make_run(durations=(10.0, 20.0, 30.0))
    assert detect_bottlenecks(run, queue_depth=50) == []
    findings = detect_bottlenecks(run, queue_depth=1500)
    assert [item.kind for item in findings] == ["queue"]


def test_application_bottleneck_fallback() -> None:
    # High latency spread across stages, no dominant stage, no
    # saturated resource -> the application itself is the bottleneck.
    run = make_run(
        durations=(3000.0, 3000.0, 3000.0),
        stages={"api": 1000.0, "agent_runtime": 1000.0, "tools": 1000.0},
    )
    findings = detect_bottlenecks(run)
    assert [item.kind for item in findings] == ["application"]
