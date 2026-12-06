"""Performance baselines (V1.32 #151).

A baseline is the reference measurement of one scenario: the run
that later runs are compared against. Baselines live as JSON files
under the data directory (one file per scenario), so they survive
restarts and can be reviewed in version control. A baseline is
promoted explicitly — the platform never promotes one silently —
and a comparison always says which baseline it used and how old it
is, so a stale baseline cannot silently bless a regression.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from src.performance.harness import LoadRun


@dataclass(frozen=True)
class Baseline:
    """Reference measurement of one scenario."""

    scenario_name: str
    run_id: str
    created_at: str
    p50_ms: float
    p75_ms: float
    p95_ms: float
    p99_ms: float
    throughput_rps: float
    error_rate: float
    requests: int
    cpu_percent: float | None = None
    memory_percent: float | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "scenario_name": self.scenario_name,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "p50_ms": self.p50_ms,
            "p75_ms": self.p75_ms,
            "p95_ms": self.p95_ms,
            "p99_ms": self.p99_ms,
            "throughput_rps": self.throughput_rps,
            "error_rate": self.error_rate,
            "requests": self.requests,
            "cpu_percent": self.cpu_percent,
            "memory_percent": self.memory_percent,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Baseline":
        return cls(
            scenario_name=str(data["scenario_name"]),
            run_id=str(data["run_id"]),
            created_at=str(data["created_at"]),
            p50_ms=float(data["p50_ms"]),
            p75_ms=float(data["p75_ms"]),
            p95_ms=float(data["p95_ms"]),
            p99_ms=float(data["p99_ms"]),
            throughput_rps=float(data["throughput_rps"]),
            error_rate=float(data["error_rate"]),
            requests=int(data["requests"]),
            cpu_percent=(
                float(data["cpu_percent"])
                if data.get("cpu_percent") is not None
                else None
            ),
            memory_percent=(
                float(data["memory_percent"])
                if data.get("memory_percent") is not None
                else None
            ),
        )

    @classmethod
    def from_run(cls, run: LoadRun) -> "Baseline":
        """Build the baseline of ``run`` (the run becomes the reference)."""
        resources = run.metrics.resources_end
        return cls(
            scenario_name=run.scenario.name,
            run_id=run.run_id,
            created_at=run.finished_at,
            p50_ms=run.metrics.latency.p50_ms,
            p75_ms=run.metrics.latency.p75_ms,
            p95_ms=run.metrics.latency.p95_ms,
            p99_ms=run.metrics.latency.p99_ms,
            throughput_rps=run.metrics.throughput_rps,
            error_rate=run.metrics.error_rate,
            requests=run.metrics.requests,
            cpu_percent=(resources.cpu_percent if resources is not None else None),
            memory_percent=(
                resources.memory_percent if resources is not None else None
            ),
        )


@dataclass(frozen=True)
class BaselineComparison:
    """How one run compares to its baseline."""

    baseline_run_id: str
    p95_change_percent: float | None
    throughput_change_percent: float | None
    error_rate_delta: float | None
    is_regression: bool
    reasons: list[str]

    def to_dict(self) -> dict[str, object]:
        return {
            "baseline_run_id": self.baseline_run_id,
            "p95_change_percent": self.p95_change_percent,
            "throughput_change_percent": self.throughput_change_percent,
            "error_rate_delta": self.error_rate_delta,
            "is_regression": self.is_regression,
            "reasons": list(self.reasons),
        }


def compare_to_baseline(
    run: LoadRun,
    baseline: Baseline,
    *,
    regression_latency_pct: float,
    regression_error_delta: float,
) -> BaselineComparison:
    """Compare ``run`` against ``baseline``.

    A regression is a p95 latency increase of at least
    ``regression_latency_pct`` (default 25%) or an error-rate
    increase of at least ``regression_error_delta`` (default 2
    points). When either side has no successful samples, the
    affected delta is ``None`` and is not counted as a regression —
    missing data is reported, never treated as improvement.
    """
    reasons: list[str] = []
    p95_change: float | None = None
    throughput_change: float | None = None
    if baseline.p95_ms > 0 and run.metrics.latency.count > 0:
        p95_change = (
            (run.metrics.latency.p95_ms - baseline.p95_ms) / baseline.p95_ms * 100.0
        )
        if p95_change >= regression_latency_pct * 100.0:
            reasons.append(
                f"p95 latency rose {p95_change:.1f}% over baseline "
                f"({baseline.p95_ms:.1f} ms -> "
                f"{run.metrics.latency.p95_ms:.1f} ms)"
            )
    if baseline.throughput_rps > 0 and run.metrics.requests > 0:
        throughput_change = (
            (run.metrics.throughput_rps - baseline.throughput_rps)
            / baseline.throughput_rps
            * 100.0
        )
        if throughput_change <= -regression_latency_pct * 100.0:
            reasons.append(
                f"throughput fell {abs(throughput_change):.1f}% below "
                f"baseline ({baseline.throughput_rps:.1f} -> "
                f"{run.metrics.throughput_rps:.1f} req/s)"
            )
    error_delta: float | None = None
    if run.metrics.requests > 0:
        error_delta = run.metrics.error_rate - baseline.error_rate
        if error_delta >= regression_error_delta:
            reasons.append(
                f"error rate rose {error_delta * 100:.1f} points over "
                f"baseline ({baseline.error_rate * 100:.1f}% -> "
                f"{run.metrics.error_rate * 100:.1f}%)"
            )
    return BaselineComparison(
        baseline_run_id=baseline.run_id,
        p95_change_percent=p95_change,
        throughput_change_percent=throughput_change,
        error_rate_delta=error_delta,
        is_regression=bool(reasons),
        reasons=reasons,
    )


class BaselineStore:
    """JSON-file storage for baselines (one file per scenario)."""

    def __init__(self, data_dir: str | Path) -> None:
        self._data_dir = Path(data_dir)

    def _path(self, scenario_name: str) -> Path:
        safe = "".join(
            char if char.isalnum() or char in ("-", "_") else "_"
            for char in scenario_name
        )
        return self._data_dir / "baselines" / f"{safe}.json"

    def save(self, baseline: Baseline) -> Path:
        """Persist ``baseline`` (creates the directory when needed)."""
        path = self._path(baseline.scenario_name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(baseline.to_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return path

    def load(self, scenario_name: str) -> Baseline | None:
        """Load the baseline of ``scenario_name`` (``None`` when absent)."""
        path = self._path(scenario_name)
        if not path.exists():
            return None
        return Baseline.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def list(self) -> list[Baseline]:
        """All stored baselines, ordered by scenario name."""
        directory = self._data_dir / "baselines"
        if not directory.exists():
            return []
        baselines = [
            Baseline.from_dict(json.loads(path.read_text(encoding="utf-8")))
            for path in sorted(directory.glob("*.json"))
        ]
        baselines.sort(key=lambda item: item.scenario_name)
        return baselines
