"""Optimization evaluation (V1.32 #151).

The performance decision model of the issue: a change is judged
on latency, throughput, cost, reliability and quality, and the
decision is one of Improve, Neutral, Regress or Reject.

- ``Improve`` — latency down at least 10% with no regression in
  throughput or error rate;
- ``Regress`` — latency up at least 10% or the error rate up;
- ``Reject`` — latency up at least 25% or the error rate over the
  configured budget (the change must not ship);
- ``Neutral`` — anything else.

Cost and cognitive quality are part of the decision only when
measured: cost is 0.0 on free local infrastructure (so it never
drives a decision by itself), and quality is "not measured"
unless the caller passes a score. A decision always lists its
reasons — a bare verdict without evidence is not useful.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.performance.harness import LoadRun

DECISION_IMPROVE = "Improve"
DECISION_NEUTRAL = "Neutral"
DECISION_REGRESS = "Regress"
DECISION_REJECT = "Reject"

IMPROVE_LATENCY_PCT = 0.10
REGRESS_LATENCY_PCT = 0.10
REJECT_LATENCY_PCT = 0.25


@dataclass(frozen=True)
class OptimizationEvaluation:
    """Before/after evaluation of one optimization."""

    before_run_id: str
    after_run_id: str
    decision: str
    latency_change_percent: float | None
    throughput_change_percent: float | None
    error_rate_delta: float | None
    cost_change: float | None
    quality_change: float | None
    reasons: list[str]

    def to_dict(self) -> dict[str, object]:
        return {
            "before_run_id": self.before_run_id,
            "after_run_id": self.after_run_id,
            "decision": self.decision,
            "latency_change_percent": self.latency_change_percent,
            "throughput_change_percent": self.throughput_change_percent,
            "error_rate_delta": self.error_rate_delta,
            "cost_change": self.cost_change,
            "quality_change": self.quality_change,
            "reasons": list(self.reasons),
        }


def evaluate_optimization(
    before: LoadRun,
    after: LoadRun,
    *,
    max_error_rate: float = 0.01,
    cost_before: float | None = None,
    cost_after: float | None = None,
    quality_before: float | None = None,
    quality_after: float | None = None,
) -> OptimizationEvaluation:
    """Evaluate an optimization by comparing ``before`` and ``after`` runs.

    Latency is compared on p95. When either run has no successful
    samples, the latency change is ``None`` and the decision cannot
    be Improve — missing data is not an improvement.
    """
    reasons: list[str] = []
    latency_change: float | None = None
    if before.metrics.latency.count > 0 and after.metrics.latency.count > 0:
        if before.metrics.latency.p95_ms > 0:
            latency_change = (
                after.metrics.latency.p95_ms - before.metrics.latency.p95_ms
            ) / before.metrics.latency.p95_ms
    throughput_change: float | None = None
    if before.metrics.throughput_rps > 0:
        throughput_change = (
            after.metrics.throughput_rps - before.metrics.throughput_rps
        ) / before.metrics.throughput_rps
    error_delta = after.metrics.error_rate - before.metrics.error_rate
    cost_change: float | None = None
    if cost_before is not None and cost_after is not None:
        cost_change = cost_after - cost_before
    quality_change: float | None = None
    if quality_before is not None and quality_after is not None:
        quality_change = quality_after - quality_before

    if latency_change is not None:
        reasons.append(f"p95 latency changed {latency_change * 100:+.1f}%")
    else:
        reasons.append("p95 latency change unknown (missing samples)")
    if throughput_change is not None:
        reasons.append(f"throughput changed {throughput_change * 100:+.1f}%")
    reasons.append(f"error rate changed {error_delta * 100:+.2f} points")
    if cost_change is not None:
        reasons.append(f"cost changed {cost_change:+.4f}")
    else:
        reasons.append("cost not measured (local infrastructure is free)")
    if quality_change is not None:
        reasons.append(f"cognitive quality changed {quality_change:+.3f}")
    else:
        reasons.append("cognitive quality not measured")

    decision = DECISION_NEUTRAL
    if after.metrics.error_rate > max_error_rate:
        decision = DECISION_REJECT
        reasons.append(
            f"error rate {after.metrics.error_rate * 100:.2f}% over budget "
            f"{max_error_rate * 100:.2f}%: reject"
        )
    elif latency_change is not None and latency_change >= REJECT_LATENCY_PCT:
        decision = DECISION_REJECT
        reasons.append(
            f"p95 latency up {latency_change * 100:.1f}% (>= "
            f"{REJECT_LATENCY_PCT * 100:.0f}%): reject"
        )
    elif latency_change is not None and latency_change <= -IMPROVE_LATENCY_PCT:
        if (
            (throughput_change is None or throughput_change >= 0)
            and error_delta <= 0
            and (quality_change is None or quality_change >= 0)
        ):
            decision = DECISION_IMPROVE
            reasons.append("latency down with no regression: improve")
        else:
            decision = DECISION_NEUTRAL
            reasons.append(
                "latency down but throughput, errors or quality regressed: " "neutral"
            )
    elif latency_change is not None and latency_change >= REGRESS_LATENCY_PCT:
        decision = DECISION_REGRESS
        reasons.append("latency up: regress")
    elif error_delta > 0:
        decision = DECISION_REGRESS
        reasons.append("error rate up: regress")
    elif quality_change is not None and quality_change < 0:
        decision = DECISION_REGRESS
        reasons.append("cognitive quality down: regress")

    return OptimizationEvaluation(
        before_run_id=before.run_id,
        after_run_id=after.run_id,
        decision=decision,
        latency_change_percent=latency_change,
        throughput_change_percent=throughput_change,
        error_rate_delta=error_delta,
        cost_change=cost_change,
        quality_change=quality_change,
        reasons=reasons,
    )
