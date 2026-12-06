"""Latency and throughput metrics (V1.32 #151).

Pure functions over recorded samples. Percentiles use the
nearest-rank method (the same one the #159 observability platform
uses), so a p95 is always an observed value, never an
interpolation. An empty sample set reports 0.0 for every latency
statistic and ``None`` for the sample count — a run with no samples
never pretends to have measured anything.
"""

from __future__ import annotations

import math
import os
import resource
import time
from dataclasses import dataclass, field


def percentile(values: list[float], ratio: float) -> float:
    """Return one percentile of ``values`` (0.0 when empty).

    ``ratio`` is in [0, 1]; nearest-rank: the value at
    ``ceil(ratio * n)`` of the sorted samples.
    """
    if not values:
        return 0.0
    ordered = sorted(values)
    index = math.ceil(ratio * len(ordered)) - 1
    return ordered[max(0, min(index, len(ordered) - 1))]


@dataclass(frozen=True)
class Sample:
    """One measured request (or one measured operation).

    ``duration_ms`` is the wall-clock latency of the whole
    operation. ``stage_durations_ms`` splits it by pipeline stage
    (``api``, ``agent_runtime``, ``cognitive_pipeline``, ``database``,
    ``retrieval``, ``tools``, ``provider``) when the target reports
    them; it may be empty. ``status`` is ``"ok"`` or ``"error"``.
    """

    duration_ms: float
    status: str = "ok"
    error: str | None = None
    stage_durations_ms: dict[str, float] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass(frozen=True)
class LatencyStats:
    """Latency distribution of one set of samples."""

    count: int
    minimum_ms: float
    maximum_ms: float
    mean_ms: float
    p50_ms: float
    p75_ms: float
    p95_ms: float
    p99_ms: float

    def to_dict(self) -> dict[str, float | int]:
        return {
            "count": self.count,
            "min_ms": self.minimum_ms,
            "max_ms": self.maximum_ms,
            "mean_ms": self.mean_ms,
            "p50_ms": self.p50_ms,
            "p75_ms": self.p75_ms,
            "p95_ms": self.p95_ms,
            "p99_ms": self.p99_ms,
        }


def latency_stats(samples: list[Sample]) -> LatencyStats:
    """Latency distribution over the *successful* samples.

    Errors carry no meaningful latency for a percentile (a timeout
    that never returned is not a 0 ms response), so they are
    excluded here and counted in the error rate instead.
    """
    durations = [s.duration_ms for s in samples if s.status == "ok"]
    if not durations:
        return LatencyStats(
            count=0,
            minimum_ms=0.0,
            maximum_ms=0.0,
            mean_ms=0.0,
            p50_ms=0.0,
            p75_ms=0.0,
            p95_ms=0.0,
            p99_ms=0.0,
        )
    return LatencyStats(
        count=len(durations),
        minimum_ms=min(durations),
        maximum_ms=max(durations),
        mean_ms=sum(durations) / len(durations),
        p50_ms=percentile(durations, 0.50),
        p75_ms=percentile(durations, 0.75),
        p95_ms=percentile(durations, 0.95),
        p99_ms=percentile(durations, 0.99),
    )


def stage_latency_stats(
    samples: list[Sample],
) -> dict[str, LatencyStats]:
    """Per-stage latency distributions (only stages that appear)."""
    by_stage: dict[str, list[float]] = {}
    for sample in samples:
        if sample.status != "ok":
            continue
        for stage, duration in sample.stage_durations_ms.items():
            by_stage.setdefault(stage, []).append(duration)
    return {
        stage: LatencyStats(
            count=len(durations),
            minimum_ms=min(durations),
            maximum_ms=max(durations),
            mean_ms=sum(durations) / len(durations),
            p50_ms=percentile(durations, 0.50),
            p75_ms=percentile(durations, 0.75),
            p95_ms=percentile(durations, 0.95),
            p99_ms=percentile(durations, 0.99),
        )
        for stage, durations in sorted(by_stage.items())
    }


@dataclass(frozen=True)
class ResourceSnapshot:
    """Process resource usage at one instant (stdlib only).

    CPU percent is the process CPU time consumed over the measured
    wall-clock interval, divided by the number of CPUs — it is a
    process-level figure, not a machine-level one, and is labelled
    as such wherever it is reported. Memory is the process peak
    resident set size (``ru_maxrss``); the percent is against the
    machine's total RAM when it can be read, otherwise 0.0 with the
    absolute figure still reported.
    """

    timestamp: float
    cpu_percent: float
    memory_mb: float
    memory_percent: float
    load_average_1m: float | None = None

    def to_dict(self) -> dict[str, float | None]:
        return {
            "timestamp": self.timestamp,
            "cpu_percent": self.cpu_percent,
            "memory_mb": self.memory_mb,
            "memory_percent": self.memory_percent,
            "load_average_1m": self.load_average_1m,
        }


def _total_memory_mb() -> float:
    """Machine RAM in MB, or 0.0 when it cannot be read."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    return float(parts[1]) / 1024.0
    except OSError:
        return 0.0
    return 0.0


class ResourceMeter:
    """Measures process CPU/memory over a timed interval."""

    def __init__(self) -> None:
        self._start_wall = time.perf_counter()
        self._start_cpu = time.process_time()
        self._start_timestamp = time.time()

    def snapshot(self) -> ResourceSnapshot:
        """Snapshot now, with CPU% since this meter was created."""
        wall = time.perf_counter() - self._start_wall
        cpu_time = time.process_time() - self._start_cpu
        cpu_count = os.cpu_count() or 1
        cpu_percent = (cpu_time / wall / cpu_count * 100.0) if wall > 0 else 0.0
        maxrss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux reports ru_maxrss in KiB; macOS in bytes.
        memory_mb = (
            maxrss_kb / 1024.0 if maxrss_kb < 10**9 else maxrss_kb / (1024.0 * 1024.0)
        )
        total_mb = _total_memory_mb()
        memory_percent = (memory_mb / total_mb * 100.0) if total_mb > 0 else 0.0
        try:
            load_1m: float | None = os.getloadavg()[0]
        except (AttributeError, OSError):
            load_1m = None
        return ResourceSnapshot(
            timestamp=time.time(),
            cpu_percent=cpu_percent,
            memory_mb=memory_mb,
            memory_percent=memory_percent,
            load_average_1m=load_1m,
        )


@dataclass(frozen=True)
class RunMetrics:
    """Aggregate metrics of one load run."""

    requests: int
    errors: int
    error_rate: float
    throughput_rps: float
    duration_seconds: float
    concurrent_executions: int
    latency: LatencyStats
    stages: dict[str, LatencyStats]
    resources_start: ResourceSnapshot | None = None
    resources_end: ResourceSnapshot | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "requests": self.requests,
            "errors": self.errors,
            "error_rate": self.error_rate,
            "throughput_rps": self.throughput_rps,
            "duration_seconds": self.duration_seconds,
            "concurrent_executions": self.concurrent_executions,
            "latency": self.latency.to_dict(),
            "stages": {name: stats.to_dict() for name, stats in self.stages.items()},
            "resources_start": (
                self.resources_start.to_dict()
                if self.resources_start is not None
                else None
            ),
            "resources_end": (
                self.resources_end.to_dict() if self.resources_end is not None else None
            ),
        }


def compute_run_metrics(
    samples: list[Sample],
    *,
    duration_seconds: float,
    concurrent_executions: int,
    resources_start: ResourceSnapshot | None = None,
    resources_end: ResourceSnapshot | None = None,
) -> RunMetrics:
    """Aggregate ``samples`` into :class:`RunMetrics`.

    Throughput is requests per measured second (0.0 when the
    duration is not positive — a run with no elapsed time measured
    nothing). The error rate is errors / requests (0.0 with no
    requests).
    """
    requests = len(samples)
    errors = sum(1 for sample in samples if sample.status != "ok")
    error_rate = (errors / requests) if requests else 0.0
    throughput = (requests / duration_seconds) if duration_seconds > 0 else 0.0
    return RunMetrics(
        requests=requests,
        errors=errors,
        error_rate=error_rate,
        throughput_rps=throughput,
        duration_seconds=duration_seconds,
        concurrent_executions=concurrent_executions,
        latency=latency_stats(samples),
        stages=stage_latency_stats(samples),
        resources_start=resources_start,
        resources_end=resources_end,
    )
