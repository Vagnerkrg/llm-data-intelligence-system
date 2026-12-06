"""Performance gates and SLO validation (V1.32 #151).

A gate evaluates one load run against the configured budgets and
returns a verdict per check plus an overall verdict:

- ``PASS`` — every check inside its budget;
- ``WARNING`` — at least one check within 80% of its budget (or a
  missing signal that prevents a check);
- ``FAIL`` — at least one check over budget, or the run has no
  successful samples at all (a run that measured nothing cannot
  pass a gate).

Checks (from issue #151): latency validation, throughput
validation, error validation, resource validation and SLO
validation. The SLO thresholds reuse the #159 SLOs (95% of
executions under 2000 ms, error rate at most 1%, success at
least 99%) so the gate and the observability SLOs cannot disagree
about what "good" means.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.performance.config import WARNING_RATIO, PerformanceConfig
from src.performance.harness import LoadRun

VERDICT_PASS = "PASS"
VERDICT_WARNING = "WARNING"
VERDICT_FAIL = "FAIL"

CHECK_LATENCY = "latency"
CHECK_THROUGHPUT = "throughput"
CHECK_ERROR = "error"
CHECK_RESOURCE = "resource"
CHECK_SLO = "slo"


@dataclass(frozen=True)
class GateCheck:
    """One gate check and its verdict."""

    name: str
    verdict: str
    observed: float | None
    budget: float | None
    message: str

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "verdict": self.verdict,
            "observed": self.observed,
            "budget": self.budget,
            "message": self.message,
        }


@dataclass
class GateResult:
    """The full gate evaluation of one run."""

    run_id: str
    verdict: str
    checks: list[GateCheck] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "verdict": self.verdict,
            "checks": [check.to_dict() for check in self.checks],
        }


def _verdict_for(observed: float, budget: float) -> str:
    if observed > budget:
        return VERDICT_FAIL
    if observed > budget * WARNING_RATIO:
        return VERDICT_WARNING
    return VERDICT_PASS


def evaluate_gate(run: LoadRun, config: PerformanceConfig) -> GateResult:
    """Evaluate ``run`` against ``config`` budgets."""
    checks: list[GateCheck] = []
    metrics = run.metrics

    if metrics.latency.count == 0:
        checks.append(
            GateCheck(
                name=CHECK_LATENCY,
                verdict=VERDICT_FAIL,
                observed=None,
                budget=config.p95_latency_ms,
                message="no successful samples: latency cannot be validated",
            )
        )
    else:
        p95 = metrics.latency.p95_ms
        checks.append(
            GateCheck(
                name=CHECK_LATENCY,
                verdict=_verdict_for(p95, config.p95_latency_ms),
                observed=p95,
                budget=config.p95_latency_ms,
                message=f"p95 latency {p95:.1f} ms against budget "
                f"{config.p95_latency_ms:.1f} ms",
            )
        )
        p99 = metrics.latency.p99_ms
        checks.append(
            GateCheck(
                name=f"{CHECK_LATENCY}.p99",
                verdict=_verdict_for(p99, config.p99_latency_ms),
                observed=p99,
                budget=config.p99_latency_ms,
                message=f"p99 latency {p99:.1f} ms against budget "
                f"{config.p99_latency_ms:.1f} ms",
            )
        )

    throughput = metrics.throughput_rps
    if throughput < config.min_throughput_rps:
        throughput_verdict = VERDICT_FAIL
    elif throughput < config.min_throughput_rps / WARNING_RATIO:
        throughput_verdict = VERDICT_WARNING
    else:
        throughput_verdict = VERDICT_PASS
    checks.append(
        GateCheck(
            name=CHECK_THROUGHPUT,
            verdict=throughput_verdict,
            observed=throughput,
            budget=config.min_throughput_rps,
            message=f"throughput {throughput:.2f} req/s against floor "
            f"{config.min_throughput_rps:.2f} req/s",
        )
    )

    error_rate = metrics.error_rate
    if error_rate > config.max_error_rate:
        error_verdict = VERDICT_FAIL
    elif error_rate > config.max_error_rate * WARNING_RATIO:
        error_verdict = VERDICT_WARNING
    else:
        error_verdict = VERDICT_PASS
    checks.append(
        GateCheck(
            name=CHECK_ERROR,
            verdict=error_verdict,
            observed=error_rate,
            budget=config.max_error_rate,
            message=f"error rate {error_rate * 100:.2f}% against budget "
            f"{config.max_error_rate * 100:.2f}%",
        )
    )

    resources = metrics.resources_end
    if resources is None:
        checks.append(
            GateCheck(
                name=CHECK_RESOURCE,
                verdict=VERDICT_WARNING,
                observed=None,
                budget=None,
                message="no resource snapshot: resource use not validated",
            )
        )
    else:
        cpu = resources.cpu_percent
        checks.append(
            GateCheck(
                name=f"{CHECK_RESOURCE}.cpu",
                verdict=_verdict_for(cpu, config.max_cpu_percent),
                observed=cpu,
                budget=config.max_cpu_percent,
                message=f"CPU {cpu:.1f}% against ceiling "
                f"{config.max_cpu_percent:.1f}%",
            )
        )
        memory = resources.memory_percent
        if memory > 0:
            checks.append(
                GateCheck(
                    name=f"{CHECK_RESOURCE}.memory",
                    verdict=_verdict_for(memory, config.max_memory_percent),
                    observed=memory,
                    budget=config.max_memory_percent,
                    message=f"memory {memory:.1f}% against ceiling "
                    f"{config.max_memory_percent:.1f}%",
                )
            )
        else:
            checks.append(
                GateCheck(
                    name=f"{CHECK_RESOURCE}.memory",
                    verdict=VERDICT_WARNING,
                    observed=None,
                    budget=config.max_memory_percent,
                    message="total machine memory unreadable: memory "
                    "percent not validated (absolute MB still reported)",
                )
            )

    # SLO validation: the fraction of successful samples under the
    # SLO latency threshold must reach the configured fraction. The
    # WARNING band is narrow (5 points below the target): an SLO is
    # a hard requirement, and 80% compliance is a failure, not a
    # warning.
    if metrics.latency.count == 0:
        checks.append(
            GateCheck(
                name=CHECK_SLO,
                verdict=VERDICT_FAIL,
                observed=None,
                budget=config.slo_latency_fraction,
                message="no successful samples: SLO cannot be validated",
            )
        )
    else:
        under = sum(
            1
            for sample in run.samples
            if sample.status == "ok" and sample.duration_ms <= config.slo_latency_ms
        )
        fraction = under / metrics.latency.count
        if fraction >= config.slo_latency_fraction:
            slo_verdict = VERDICT_PASS
        elif fraction >= config.slo_latency_fraction - 0.05:
            slo_verdict = VERDICT_WARNING
        else:
            slo_verdict = VERDICT_FAIL
        checks.append(
            GateCheck(
                name=CHECK_SLO,
                verdict=slo_verdict,
                observed=fraction,
                budget=config.slo_latency_fraction,
                message=f"{fraction * 100:.1f}% of executions under "
                f"{config.slo_latency_ms:.0f} ms (SLO "
                f"{config.slo_latency_fraction * 100:.0f}%)",
            )
        )

    if any(check.verdict == VERDICT_FAIL for check in checks):
        verdict = VERDICT_FAIL
    elif any(check.verdict == VERDICT_WARNING for check in checks):
        verdict = VERDICT_WARNING
    else:
        verdict = VERDICT_PASS
    return GateResult(run_id=run.run_id, verdict=verdict, checks=checks)
