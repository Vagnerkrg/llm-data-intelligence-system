"""Capacity + performance correlation (V1.32 #151).

Correlates load, declared capacity, latency, cost and error rate
into one behaviour summary. Capacity comes from #150 (capacity
planning), which is not implemented yet — so the input here is a
*declared* capacity (what the operator says the deployment can
do), labelled as such everywhere it appears. Cost is the local
price model from #158/#159: 0.0 by default, because the track
runs on free local infrastructure.

The saturation estimate is only produced when at least two runs
of the same scenario exist at different loads (a line through
two measured points); with a single run the report says the
estimate needs more data instead of extrapolating from one point.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.performance.harness import LoadRun

# Local cost model: free infrastructure, so every cost is 0.0
# unless the caller passes an explicit per-request cost.
DEFAULT_COST_PER_REQUEST = 0.0


@dataclass(frozen=True)
class CapacityInput:
    """Declared capacity of the deployment under test.

    ``declared`` is always True: these numbers come from the
    operator (or from #150, once it exists), not from measurement.
    """

    max_rps: float
    max_concurrent: int
    cpu_cores: int
    memory_gb: float
    declared: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "max_rps": self.max_rps,
            "max_concurrent": self.max_concurrent,
            "cpu_cores": self.cpu_cores,
            "memory_gb": self.memory_gb,
            "declared": self.declared,
        }


@dataclass(frozen=True)
class Correlation:
    """Load + capacity + latency + cost + error rate, correlated."""

    run_id: str
    throughput_utilization_percent: float | None
    concurrency_utilization_percent: float | None
    headroom_rps: float | None
    estimated_saturation_rps: float | None
    estimated_cost: float
    error_rate: float
    p95_ms: float
    behaviour: str
    notes: list[str]

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "throughput_utilization_percent": self.throughput_utilization_percent,
            "concurrency_utilization_percent": self.concurrency_utilization_percent,
            "headroom_rps": self.headroom_rps,
            "estimated_saturation_rps": self.estimated_saturation_rps,
            "estimated_cost": self.estimated_cost,
            "error_rate": self.error_rate,
            "p95_ms": self.p95_ms,
            "behaviour": self.behaviour,
            "notes": list(self.notes),
        }


def correlate(
    run: LoadRun,
    capacity: CapacityInput,
    *,
    cost_per_request: float = DEFAULT_COST_PER_REQUEST,
    other_runs_same_scenario: list[LoadRun] | None = None,
) -> Correlation:
    """Correlate ``run`` with ``capacity``.

    Behaviour is one of ``under-utilized`` (throughput below 50%
    of capacity), ``healthy`` (50–80%), ``near-saturation``
    (80–100%) or ``over-capacity`` (above capacity, or the error
    rate is over 1%).
    """
    notes: list[str] = []
    metrics = run.metrics
    throughput_utilization: float | None = None
    headroom: float | None = None
    if capacity.max_rps > 0:
        throughput_utilization = metrics.throughput_rps / capacity.max_rps * 100.0
        headroom = capacity.max_rps - metrics.throughput_rps
    concurrency_utilization: float | None = None
    if capacity.max_concurrent > 0:
        concurrency_utilization = (
            metrics.concurrent_executions / capacity.max_concurrent * 100.0
        )

    estimated_saturation: float | None = None
    points = [
        (other.metrics.throughput_rps, other.metrics.latency.p95_ms)
        for other in (other_runs_same_scenario or [])
        if other.metrics.latency.count > 0
    ]
    points.append((metrics.throughput_rps, metrics.latency.p95_ms))
    points = sorted(set(points))
    if len(points) >= 2:
        # Two measured points: linear interpolation of the load at
        # which p95 would reach 2000 ms (the SLO threshold). Only
        # meaningful when latency rises with load.
        (x1, y1), (x2, y2) = points[0], points[-1]
        if x2 > x1 and y2 > y1:
            slope = (y2 - y1) / (x2 - x1)
            if slope > 0:
                estimated_saturation = x1 + (2000.0 - y1) / slope
                if estimated_saturation < 0:
                    estimated_saturation = None
        if estimated_saturation is None:
            notes.append(
                "saturation estimate unavailable: latency does not rise "
                "with load across the measured runs"
            )
    else:
        notes.append(
            "saturation estimate needs at least two runs of the same "
            "scenario at different loads"
        )

    estimated_cost = metrics.requests * cost_per_request
    if metrics.error_rate > 0.01:
        behaviour = "over-capacity"
        notes.append("error rate above 1%: the system is failing, not scaling")
    elif throughput_utilization is None:
        behaviour = "unknown"
        notes.append("declared capacity has no max_rps: utilization unknown")
    elif throughput_utilization >= 100.0:
        behaviour = "over-capacity"
    elif throughput_utilization >= 80.0:
        behaviour = "near-saturation"
    elif throughput_utilization >= 50.0:
        behaviour = "healthy"
    else:
        behaviour = "under-utilized"

    return Correlation(
        run_id=run.run_id,
        throughput_utilization_percent=throughput_utilization,
        concurrency_utilization_percent=concurrency_utilization,
        headroom_rps=headroom,
        estimated_saturation_rps=estimated_saturation,
        estimated_cost=estimated_cost,
        error_rate=metrics.error_rate,
        p95_ms=metrics.latency.p95_ms,
        behaviour=behaviour,
        notes=notes,
    )
