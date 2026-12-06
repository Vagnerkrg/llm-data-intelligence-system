"""Shared helpers for the performance tests (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.harness import LoadRun
from src.performance.metrics import ResourceSnapshot, Sample, compute_run_metrics
from src.performance.scenarios import Scenario


def _default_resources() -> ResourceSnapshot:
    """A modest resource snapshot, like a real runner records."""
    return ResourceSnapshot(
        timestamp=0.0,
        cpu_percent=10.0,
        memory_mb=100.0,
        memory_percent=20.0,
    )


def make_run(
    *,
    durations: tuple[float, ...] = (10.0, 20.0, 30.0, 40.0, 50.0),
    errors: int = 0,
    scenario_name: str = "normal",
    kind: str = "load",
    vus: int = 5,
    duration: float = 1.0,
    stages: dict[str, float] | None = None,
    run_id: str = "run-0001",
    target: str = "test",
) -> LoadRun:
    """Build a :class:`LoadRun` from literal durations (no execution)."""
    samples = [
        Sample(
            duration_ms=duration_ms,
            status="ok",
            stage_durations_ms=dict(stages or {}),
        )
        for duration_ms in durations
    ]
    for _ in range(errors):
        samples.append(Sample(duration_ms=0.0, status="error", error="boom"))
    metrics = compute_run_metrics(
        samples,
        duration_seconds=duration,
        concurrent_executions=vus,
        resources_start=_default_resources(),
        resources_end=_default_resources(),
    )
    return LoadRun(
        run_id=run_id,
        scenario=Scenario(
            name=scenario_name,
            kind=kind,
            virtual_users=vus,
            duration_seconds=int(duration),
        ),
        started_at="2026-01-01T00:00:00+00:00",
        finished_at="2026-01-01T00:00:01+00:00",
        samples=samples,
        metrics=metrics,
        target=target,
    )


@pytest.fixture()
def fast_run() -> LoadRun:
    """A small healthy run (p95 50 ms, no errors)."""
    return make_run()


@pytest.fixture()
def slow_run() -> LoadRun:
    """A run over the default p95 budget (p95 3000 ms)."""
    return make_run(
        durations=(1000.0, 2000.0, 3000.0, 3000.0, 3000.0),
        run_id="run-0002",
    )
