"""Release monitoring and regression detection.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

A release is observable when it leaves a marker: a deployment
event (see ``src/deployment/notifications.py``) records the
artifact tag, the environment and the timestamp. Regression
detection compares the metric window before a marker with the
window after it. A release regressed when the error rate rose by
more than the configured delta or the p95 latency grew by more
than the configured ratio — with a minimum sample count, so a
quiet window never convicts a release on two executions.

The comparison is pure: it takes windows, not live traffic, so
tests and the platform evaluate the same code path.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from src.observability.services.config import ObservabilityConfig


@dataclass(frozen=True)
class ReleaseMarker:
    """One deployment marker for release monitoring."""

    artifact_tag: str
    environment: str
    deployed_at: datetime


@dataclass(frozen=True)
class MetricWindow:
    """Error rate and latency of one time window."""

    error_rate: float
    p95_latency_ms: float
    sample_count: int


@dataclass(frozen=True)
class RegressionReport:
    """The verdict of one before/after comparison."""

    regressed: bool
    inconclusive: bool
    error_rate_regression: bool
    latency_regression: bool
    details: Dict[str, float]
    recommendation: str


def detect_regression(
    before: MetricWindow,
    after: MetricWindow,
    *,
    min_samples: int = 30,
    error_rate_delta: float = 0.02,
    latency_ratio: float = 0.25,
) -> RegressionReport:
    """Compare the windows before and after a release."""
    if before.sample_count < min_samples or after.sample_count < min_samples:
        return RegressionReport(
            regressed=False,
            inconclusive=True,
            error_rate_regression=False,
            latency_regression=False,
            details={
                "before_error_rate": before.error_rate,
                "after_error_rate": after.error_rate,
                "before_p95_latency_ms": before.p95_latency_ms,
                "after_p95_latency_ms": after.p95_latency_ms,
                "before_samples": float(before.sample_count),
                "after_samples": float(after.sample_count),
            },
            recommendation=(
                "Not enough samples to judge this release; "
                "collect more executions before deciding."
            ),
        )

    error_delta = after.error_rate - before.error_rate
    latency_delta = after.p95_latency_ms - before.p95_latency_ms
    latency_growth = (
        latency_delta / before.p95_latency_ms
        if before.p95_latency_ms > 0
        else 0.0
    )
    error_regression = error_delta > error_rate_delta
    latency_regression = latency_growth > latency_ratio
    regressed = error_regression or latency_regression

    if regressed:
        reasons = []
        if error_regression:
            reasons.append(
                f"error rate rose {error_delta:.3f} "
                f"(limit {error_rate_delta:.3f})"
            )
        if latency_regression:
            reasons.append(
                f"p95 latency grew {latency_growth:.0%} "
                f"(limit {latency_ratio:.0%})"
            )
        recommendation = (
            "Regression detected: " + "; ".join(reasons) + ". "
            "Consider rolling back to the previous artifact."
        )
    else:
        recommendation = "No regression detected in this release."

    return RegressionReport(
        regressed=regressed,
        inconclusive=False,
        error_rate_regression=error_regression,
        latency_regression=latency_regression,
        details={
            "before_error_rate": before.error_rate,
            "after_error_rate": after.error_rate,
            "error_rate_delta": error_delta,
            "before_p95_latency_ms": before.p95_latency_ms,
            "after_p95_latency_ms": after.p95_latency_ms,
            "latency_growth_ratio": latency_growth,
            "before_samples": float(before.sample_count),
            "after_samples": float(after.sample_count),
        },
        recommendation=recommendation,
    )


class ReleaseMonitor:
    """Record deployment markers and judge releases."""

    def __init__(
        self,
        config: Optional[ObservabilityConfig] = None,
    ) -> None:
        cfg = config or ObservabilityConfig()
        self.min_samples = cfg.regression_min_samples
        self.error_rate_delta = cfg.regression_error_rate_delta
        self.latency_ratio = cfg.regression_latency_ratio
        self._markers: List[ReleaseMarker] = []

    def record_deployment(self, marker: ReleaseMarker) -> None:
        """Record one deployment marker."""
        self._markers.append(marker)

    def markers(self) -> List[ReleaseMarker]:
        """Return recorded markers, oldest first."""
        return list(self._markers)

    def evaluate(
        self,
        marker: ReleaseMarker,
        before: MetricWindow,
        after: MetricWindow,
    ) -> RegressionReport:
        """Judge one release against its before/after windows."""
        return detect_regression(
            before,
            after,
            min_samples=self.min_samples,
            error_rate_delta=self.error_rate_delta,
            latency_ratio=self.latency_ratio,
        )
