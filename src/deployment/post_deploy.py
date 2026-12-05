"""Post-deployment validation: before/after comparison.

V1.32 — Cloud & Deployment (ADR-019-003, issue #154).

A deployment is not done when the container starts — it is done when
the new version behaves at least as well as the old one. This module
compares a metric snapshot taken before the deployment with one taken
after it, and returns a verdict with one check per metric.

Design rules:

- Pure data in, pure data out: no HTTP, no provider SDK. The caller
  (``scripts/post_deploy_validate.py``) collects the snapshots; this
  module only judges them, so it is unit-testable and runs the same
  in CI and on a laptop.
- Two modes: with a baseline snapshot the checks are relative
  (regression vs. the previous version); without one they are
  absolute (the new version must be healthy on its own). A first
  deployment has no baseline, so it validates against the absolute
  thresholds instead of failing for lack of history.
- Thresholds are explicit and conservative: latency may grow 25%,
  error rate may grow 1 point, throughput may fall 20% — beyond
  that the deployment is a regression and the pipeline must roll
  back (issue #154 rollback model).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class MetricSnapshot:
    """One point-in-time view of the API's behaviour."""

    latency_p95_ms: float
    error_rate: float  # fraction of requests failing, 0.0 - 1.0
    throughput_rps: float
    timestamp: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "latency_p95_ms": self.latency_p95_ms,
            "error_rate": self.error_rate,
            "throughput_rps": self.throughput_rps,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MetricSnapshot":
        return cls(
            latency_p95_ms=float(data["latency_p95_ms"]),
            error_rate=float(data["error_rate"]),
            throughput_rps=float(data["throughput_rps"]),
            timestamp=str(data.get("timestamp", "")),
        )


@dataclass(frozen=True)
class Thresholds:
    """What counts as a regression (relative) or unhealthy (absolute)."""

    max_latency_increase_ratio: float = 0.25
    max_error_rate_increase: float = 0.01
    min_throughput_ratio: float = 0.8
    max_latency_p95_ms: float = 2000.0
    max_error_rate: float = 0.05


@dataclass(frozen=True)
class CheckResult:
    """One check of the post-deployment validation."""

    name: str
    passed: bool
    detail: str

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "passed": self.passed,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class PostDeployReport:
    """Verdict of a post-deployment validation."""

    checks: tuple[CheckResult, ...] = ()

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    def to_dict(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "checks": [check.to_dict() for check in self.checks],
        }


def validate_post_deploy(
    before: MetricSnapshot | None,
    after: MetricSnapshot,
    thresholds: Thresholds | None = None,
) -> PostDeployReport:
    """Compare ``after`` against ``before`` (or absolute thresholds).

    With a baseline, every check is relative to the previous version;
    without one, only the absolute health checks run.
    """
    limits = thresholds or Thresholds()
    checks: list[CheckResult] = []

    checks.append(
        CheckResult(
            name="latency_absolute",
            passed=after.latency_p95_ms <= limits.max_latency_p95_ms,
            detail=(
                f"p95 latency {after.latency_p95_ms:.0f}ms "
                f"(max {limits.max_latency_p95_ms:.0f}ms)"
            ),
        )
    )
    checks.append(
        CheckResult(
            name="error_rate_absolute",
            passed=after.error_rate <= limits.max_error_rate,
            detail=(
                f"error rate {after.error_rate:.3f} "
                f"(max {limits.max_error_rate:.3f})"
            ),
        )
    )

    if before is not None:
        checks.append(
            CheckResult(
                name="latency_regression",
                passed=after.latency_p95_ms
                <= before.latency_p95_ms
                * (1 + limits.max_latency_increase_ratio),
                detail=(
                    f"p95 latency {before.latency_p95_ms:.0f}ms -> "
                    f"{after.latency_p95_ms:.0f}ms "
                    f"(max +{limits.max_latency_increase_ratio:.0%})"
                ),
            )
        )
        checks.append(
            CheckResult(
                name="error_rate_regression",
                passed=after.error_rate
                <= before.error_rate + limits.max_error_rate_increase,
                detail=(
                    f"error rate {before.error_rate:.3f} -> "
                    f"{after.error_rate:.3f} "
                    f"(max +{limits.max_error_rate_increase:.3f})"
                ),
            )
        )
        checks.append(
            CheckResult(
                name="throughput_regression",
                passed=after.throughput_rps
                >= before.throughput_rps * limits.min_throughput_ratio,
                detail=(
                    f"throughput {before.throughput_rps:.1f} -> "
                    f"{after.throughput_rps:.1f} rps "
                    f"(min {limits.min_throughput_ratio:.0%} of before)"
                ),
            )
        )

    return PostDeployReport(checks=tuple(checks))
