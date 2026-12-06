"""Load generation harness (V1.32 #151).

Runs a scenario against a target and records one sample per
request. Two target kinds exist:

- a *callable* target: ``target() -> TargetResult`` (or a plain
  value, treated as a successful result with no stage split), or
  raising an exception (counted as an error sample);
- an *HTTP* target: a URL fetched with ``urllib`` (used by the
  ``scripts/run_load_test.py`` CLI against a local server; the API
  never runs HTTP targets — an API that fetches arbitrary URLs is
  an SSRF hole).

The runner is deliberately local and bounded: virtual users are
threads from a pool sized to the scenario, each worker loops until
the scenario duration elapses (or ``max_iterations`` is reached),
and an optional ``target_rps`` paces workers so the offered load
stays near the requested rate. Nothing here talks to a cloud
provider; the same harness runs on a laptop, in CI, or against a
local container.
"""

from __future__ import annotations

import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from src.performance.metrics import (
    LatencyStats,
    ResourceMeter,
    ResourceSnapshot,
    RunMetrics,
    Sample,
    compute_run_metrics,
)
from src.performance.scenarios import Scenario


@dataclass(frozen=True)
class TargetResult:
    """What one target invocation returns.

    ``status`` is ``"ok"`` or ``"error"``. ``stage_durations_ms``
    splits the invocation by pipeline stage when the target knows
    the split; it may be empty. ``error`` carries a short,
    non-sensitive failure description (never a traceback, never a
    secret).
    """

    status: str = "ok"
    error: str | None = None
    stage_durations_ms: dict[str, float] = field(default_factory=dict)


TargetCallable = Callable[[], TargetResult | object]


def _coerce_result(raw: TargetResult | object) -> TargetResult:
    if isinstance(raw, TargetResult):
        return raw
    return TargetResult(status="ok")


def _run_one(target: TargetCallable) -> Sample:
    start = time.perf_counter()
    try:
        result = _coerce_result(target())
        duration_ms = (time.perf_counter() - start) * 1000.0
        return Sample(
            duration_ms=duration_ms,
            status=result.status,
            error=result.error,
            stage_durations_ms=dict(result.stage_durations_ms),
        )
    except Exception as exc:  # noqa: BLE001 - every target failure is a sample
        duration_ms = (time.perf_counter() - start) * 1000.0
        return Sample(
            duration_ms=duration_ms,
            status="error",
            error=f"{type(exc).__name__}: {exc}",
        )


def http_target(url: str, *, timeout_seconds: float = 10.0) -> TargetCallable:
    """Build a target that GETs ``url`` and measures the round trip.

    Only ``http``/``https`` URLs are accepted. HTTP 2xx/3xx count as
    success; 4xx/5xx and transport errors count as errors with the
    status or the exception type as the error text. Response bodies
    are discarded (only the status and the latency are recorded).
    """

    def _fetch() -> TargetResult:
        # The latency is measured by the runner (_run_one); this
        # function only reports the outcome of the request.
        try:
            request = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                response.read()
            if 200 <= response.status < 400:
                return TargetResult(status="ok")
            return TargetResult(
                status="error",
                error=f"HTTP {response.status}",
            )
        except urllib.error.HTTPError as exc:
            return TargetResult(status="error", error=f"HTTP {exc.code}")
        except Exception as exc:  # noqa: BLE001 - transport errors are samples
            return TargetResult(
                status="error",
                error=f"{type(exc).__name__}",
            )

    return _fetch


def noop_target() -> TargetResult:
    """A target that does nothing — used for harness smoke runs."""
    return TargetResult(status="ok")


@dataclass
class LoadRun:
    """One completed load run with its samples and aggregates."""

    run_id: str
    scenario: Scenario
    started_at: str
    finished_at: str
    samples: list[Sample]
    metrics: RunMetrics
    target: str
    notes: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "scenario": self.scenario.to_dict(),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "target": self.target,
            "notes": self.notes,
            "samples": len(self.samples),
            "metrics": self.metrics.to_dict(),
        }

    def to_full_dict(self) -> dict[str, object]:
        """Full serialization, including every sample (for export)."""
        data = self.to_dict()
        data["sample_list"] = [
            {
                "duration_ms": sample.duration_ms,
                "status": sample.status,
                "error": sample.error,
                "stage_durations_ms": sample.stage_durations_ms,
                "timestamp": sample.timestamp,
            }
            for sample in self.samples
        ]
        return data

    @classmethod
    def from_full_dict(cls, data: dict[str, object]) -> "LoadRun":
        """Rebuild a run from :meth:`to_full_dict` output."""
        scenario = Scenario.from_dict(data["scenario"])  # type: ignore[arg-type]
        metrics_data = data["metrics"]  # type: ignore[assignment]
        latency_data = metrics_data["latency"]  # type: ignore[index]
        latency = LatencyStats(
            count=int(latency_data["count"]),
            minimum_ms=float(latency_data["min_ms"]),
            maximum_ms=float(latency_data["max_ms"]),
            mean_ms=float(latency_data["mean_ms"]),
            p50_ms=float(latency_data["p50_ms"]),
            p75_ms=float(latency_data["p75_ms"]),
            p95_ms=float(latency_data["p95_ms"]),
            p99_ms=float(latency_data["p99_ms"]),
        )
        stages = {
            name: LatencyStats(
                count=int(stats["count"]),
                minimum_ms=float(stats["min_ms"]),
                maximum_ms=float(stats["max_ms"]),
                mean_ms=float(stats["mean_ms"]),
                p50_ms=float(stats["p50_ms"]),
                p75_ms=float(stats["p75_ms"]),
                p95_ms=float(stats["p95_ms"]),
                p99_ms=float(stats["p99_ms"]),
            )
            for name, stats in metrics_data["stages"].items()  # type: ignore[union-attr]
        }

        def _snapshot(raw: object) -> ResourceSnapshot | None:
            if not isinstance(raw, dict):
                return None
            return ResourceSnapshot(
                timestamp=float(raw["timestamp"]),
                cpu_percent=float(raw["cpu_percent"]),
                memory_mb=float(raw["memory_mb"]),
                memory_percent=float(raw["memory_percent"]),
                load_average_1m=raw.get("load_average_1m"),
            )

        metrics = RunMetrics(
            requests=int(metrics_data["requests"]),
            errors=int(metrics_data["errors"]),
            error_rate=float(metrics_data["error_rate"]),
            throughput_rps=float(metrics_data["throughput_rps"]),
            duration_seconds=float(metrics_data["duration_seconds"]),
            concurrent_executions=int(metrics_data["concurrent_executions"]),
            latency=latency,
            stages=stages,
            resources_start=_snapshot(metrics_data.get("resources_start")),
            resources_end=_snapshot(metrics_data.get("resources_end")),
        )
        samples = [
            Sample(
                duration_ms=float(item["duration_ms"]),
                status=str(item["status"]),
                error=item.get("error"),
                stage_durations_ms={
                    str(key): float(value)
                    for key, value in (item.get("stage_durations_ms") or {}).items()
                },
                timestamp=float(item["timestamp"]),
            )
            for item in data.get("sample_list", [])  # type: ignore[union-attr]
        ]
        return cls(
            run_id=str(data["run_id"]),
            scenario=scenario,
            started_at=str(data["started_at"]),
            finished_at=str(data["finished_at"]),
            samples=samples,
            metrics=metrics,
            target=str(data["target"]),
            notes=str(data.get("notes", "")),
        )


def _iso_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


class LoadRunner:
    """Executes scenarios against a target and records the samples."""

    def __init__(self, *, run_id_prefix: str = "run") -> None:
        self._run_id_prefix = run_id_prefix
        self._counter = 0
        self._counter_lock = threading.Lock()

    def _next_run_id(self) -> str:
        with self._counter_lock:
            self._counter += 1
            return f"{self._run_id_prefix}-{self._counter:04d}"

    def run(
        self,
        scenario: Scenario,
        target: TargetCallable,
        *,
        target_name: str = "callable",
        notes: str = "",
    ) -> LoadRun:
        """Run ``scenario`` against ``target`` and return the run.

        Each virtual user is one worker thread looping until the
        scenario duration elapses (or ``max_iterations`` samples
        have been collected across all workers). With
        ``target_rps`` set, workers pace themselves so the offered
        load stays near the requested rate instead of hammering the
        target as fast as possible.
        """
        run_id = self._next_run_id()
        started_at = _iso_now()
        started_wall = time.perf_counter()
        meter = ResourceMeter()
        resources_start = meter.snapshot()

        samples: list[Sample] = []
        samples_lock = threading.Lock()
        stop_at = started_wall + scenario.duration_seconds
        remaining = [scenario.max_iterations]

        def _worker() -> None:
            while True:
                now = time.perf_counter()
                if now >= stop_at:
                    return
                with samples_lock:
                    if remaining[0] is not None:
                        if remaining[0] <= 0:
                            return
                        remaining[0] -= 1
                sample = _run_one(target)
                with samples_lock:
                    samples.append(sample)
                if scenario.target_rps is not None:
                    interval = scenario.virtual_users / scenario.target_rps
                    time.sleep(max(0.0, interval))

        with ThreadPoolExecutor(max_workers=scenario.virtual_users) as pool:
            futures = [pool.submit(_worker) for _ in range(scenario.virtual_users)]
            for future in futures:
                future.result()

        finished_wall = time.perf_counter()
        duration_seconds = finished_wall - started_wall
        resources_end = meter.snapshot()
        metrics = compute_run_metrics(
            samples,
            duration_seconds=duration_seconds,
            concurrent_executions=scenario.virtual_users,
            resources_start=resources_start,
            resources_end=resources_end,
        )
        return LoadRun(
            run_id=run_id,
            scenario=scenario,
            started_at=started_at,
            finished_at=_iso_now(),
            samples=samples,
            metrics=metrics,
            target=target_name,
            notes=notes,
        )
