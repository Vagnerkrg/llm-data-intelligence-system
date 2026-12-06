"""Service level objectives, indicators and error budgets.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

SLOs are evaluated over recorded execution samples, never over live
traffic: the functions here are pure, so tests and the API evaluate
the same code path. An execution sample is one finished execution
with its duration and outcome.

Default SLOs (targets are defaults from ``ObservabilityConfig`` and
can be overridden when the platform is constructed):

- latency: 95% of executions finish under 2000 ms in 30 days;
- error rate: fewer than 1% of executions fail in 30 days;
- execution success: at least 99% of executions succeed in 30 days.

The error budget is expressed in events: the number of "bad"
executions the SLO tolerates in the window, minus the ones already
observed. A negative remaining budget means the SLO is breached.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from src.observability.services.config import ObservabilityConfig


@dataclass(frozen=True)
class ExecutionSample:
    """One finished execution, as seen by SLO evaluation."""

    duration_ms: float
    success: bool
    timestamp: Optional[datetime] = None


@dataclass(frozen=True)
class SLO:
    """One service level objective."""

    key: str
    name: str
    description: str
    target: float
    window_days: int
    indicator: str
    latency_threshold_ms: Optional[float] = None


@dataclass(frozen=True)
class SLIReport:
    """The evaluated state of one SLO."""

    slo_key: str
    slo_name: str
    samples: int
    sli: Optional[float]
    target: float
    met: bool
    error_budget_total: int
    error_budget_consumed: int
    error_budget_remaining: int
    burn_rate: Optional[float]


def default_slos(
    config: Optional[ObservabilityConfig] = None,
) -> List[SLO]:
    """Return the default SLO catalog for the platform."""
    cfg = config or ObservabilityConfig()
    return [
        SLO(
            key="latency",
            name="Latency SLO",
            description=(
                "95% of executions finish under "
                f"{cfg.latency_threshold_ms:.0f} ms "
                f"in {cfg.slo_window_days} days."
            ),
            target=cfg.latency_target,
            window_days=cfg.slo_window_days,
            indicator="latency",
            latency_threshold_ms=cfg.latency_threshold_ms,
        ),
        SLO(
            key="error_rate",
            name="Error Rate SLO",
            description=(
                "Fewer than "
                f"{(1.0 - cfg.error_rate_target) * 100:.0f}% of executions "
                f"fail in {cfg.slo_window_days} days."
            ),
            target=cfg.error_rate_target,
            window_days=cfg.slo_window_days,
            indicator="error_rate",
        ),
        SLO(
            key="execution_success",
            name="Execution Success SLO",
            description=(
                "At least "
                f"{cfg.success_target * 100:.0f}% of executions succeed "
                f"in {cfg.slo_window_days} days."
            ),
            target=cfg.success_target,
            window_days=cfg.slo_window_days,
            indicator="execution_success",
        ),
    ]


def _latency_sli(
    samples: List[ExecutionSample],
    threshold_ms: float,
) -> float:
    """Fraction of samples under the latency threshold."""
    good = sum(
        1 for sample in samples if sample.duration_ms <= threshold_ms
    )
    return good / len(samples)


def _success_sli(samples: List[ExecutionSample]) -> float:
    """Fraction of successful samples."""
    good = sum(1 for sample in samples if sample.success)
    return good / len(samples)


def compute_sli(
    samples: List[ExecutionSample],
    slo: SLO,
) -> Optional[float]:
    """Compute the service level indicator for one SLO.

    Returns None when there are no samples: an SLO without data is
    "unknown", never 0% or 100%.
    """
    if not samples:
        return None
    if slo.indicator == "latency":
        threshold = slo.latency_threshold_ms
        if threshold is None:
            raise ValueError(
                "latency SLO requires latency_threshold_ms."
            )
        return _latency_sli(samples, threshold)
    if slo.indicator in ("error_rate", "execution_success"):
        return _success_sli(samples)
    raise ValueError(f"unknown SLO indicator {slo.indicator!r}.")


def evaluate_slo(
    samples: List[ExecutionSample],
    slo: SLO,
) -> SLIReport:
    """Evaluate one SLO over the given samples."""
    if not 0.0 < slo.target <= 1.0:
        raise ValueError("SLO target must be in (0, 1].")

    sli = compute_sli(samples, slo)
    total = len(samples)
    allowed_bad = int((1.0 - slo.target) * total)

    if sli is None:
        return SLIReport(
            slo_key=slo.key,
            slo_name=slo.name,
            samples=0,
            sli=None,
            target=slo.target,
            met=False,
            error_budget_total=allowed_bad,
            error_budget_consumed=0,
            error_budget_remaining=allowed_bad,
            burn_rate=None,
        )

    if slo.indicator == "latency":
        bad = sum(
            1
            for sample in samples
            if sample.duration_ms > (slo.latency_threshold_ms or 0.0)
        )
    else:
        bad = sum(1 for sample in samples if not sample.success)

    remaining = allowed_bad - bad
    burn_rate = None
    if allowed_bad > 0:
        burn_rate = bad / allowed_bad

    return SLIReport(
        slo_key=slo.key,
        slo_name=slo.name,
        samples=total,
        sli=sli,
        target=slo.target,
        met=sli >= slo.target,
        error_budget_total=allowed_bad,
        error_budget_consumed=bad,
        error_budget_remaining=remaining,
        burn_rate=burn_rate,
    )


def evaluate_slos(
    samples: List[ExecutionSample],
    slos: Optional[List[SLO]] = None,
    config: Optional[ObservabilityConfig] = None,
) -> List[SLIReport]:
    """Evaluate every SLO in the catalog over the samples."""
    catalog = slos if slos is not None else default_slos(config)
    return [evaluate_slo(samples, slo) for slo in catalog]


def samples_from_traces(traces) -> List[ExecutionSample]:
    """Build execution samples from observability traces.

    A trace contributes a sample only when it finished (both
    timestamps set); the duration comes from the trace itself.
    """
    samples: List[ExecutionSample] = []
    for trace in traces:
        if trace.started_at is None or trace.finished_at is None:
            continue
        duration_ms = (
            trace.finished_at - trace.started_at
        ).total_seconds() * 1000.0
        samples.append(
            ExecutionSample(
                duration_ms=duration_ms,
                success=trace.status.value == "completed",
                timestamp=trace.finished_at,
            )
        )
    return samples


def now_utc() -> datetime:
    """Return the current UTC time (test seam)."""
    return datetime.now(timezone.utc)
