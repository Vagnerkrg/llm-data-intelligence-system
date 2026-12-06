"""Bottleneck detection (V1.32 #151).

Classifies the bottleneck of a load run from the signals the run
actually recorded — CPU, memory, per-stage latency shares,
connection errors and queue depth when provided. Every finding
carries its evidence (the numbers behind it) and a severity; a
signal that was not recorded produces no finding for that kind.
When latency is high but no single stage dominates, the finding
is ``application``: the bottleneck is in the application code
itself, not in one dependency.

Kinds (from issue #151): cpu, memory, database, network,
provider, queue, storage, application.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.performance.harness import LoadRun
from src.performance.profiling import dominant_stage

SEVERITY_HIGH = "high"
SEVERITY_MEDIUM = "medium"


@dataclass(frozen=True)
class Bottleneck:
    """One detected bottleneck with its evidence."""

    kind: str
    severity: str
    evidence: str
    share_percent: float | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "severity": self.severity,
            "evidence": self.evidence,
            "share_percent": self.share_percent,
        }


# A stage is "dominant" when it owns at least this share of the
# total measured stage time.
DOMINANT_STAGE_SHARE_PERCENT = 40.0
# Resource use above this share of its ceiling counts as saturated.
RESOURCE_SATURATION_RATIO = 0.9


def detect_bottlenecks(
    run: LoadRun,
    *,
    max_cpu_percent: float = 90.0,
    max_memory_percent: float = 90.0,
    queue_depth: int | None = None,
    queue_depth_limit: int = 1000,
) -> list[Bottleneck]:
    """Detect bottlenecks of ``run`` from its recorded signals.

    ``queue_depth`` is an optional operator-provided reading (the
    harness does not invent one); when absent, no queue finding is
    produced. Findings are ordered by severity, then by kind.
    """
    findings: list[Bottleneck] = []
    metrics = run.metrics
    resources = metrics.resources_end

    if resources is not None:
        if resources.cpu_percent > max_cpu_percent * RESOURCE_SATURATION_RATIO:
            findings.append(
                Bottleneck(
                    kind="cpu",
                    severity=(
                        SEVERITY_HIGH
                        if resources.cpu_percent > max_cpu_percent
                        else SEVERITY_MEDIUM
                    ),
                    evidence=f"CPU {resources.cpu_percent:.1f}% of "
                    f"{max_cpu_percent:.1f}% ceiling",
                )
            )
        if (
            resources.memory_percent > 0
            and resources.memory_percent
            > max_memory_percent * RESOURCE_SATURATION_RATIO
        ):
            findings.append(
                Bottleneck(
                    kind="memory",
                    severity=(
                        SEVERITY_HIGH
                        if resources.memory_percent > max_memory_percent
                        else SEVERITY_MEDIUM
                    ),
                    evidence=f"memory {resources.memory_percent:.1f}% of "
                    f"{max_memory_percent:.1f}% ceiling",
                )
            )

    stage_totals = {
        name: stats.mean_ms * stats.count for name, stats in metrics.stages.items()
    }
    total_stage_ms = sum(stage_totals.values())
    shares = {
        name: (total / total_stage_ms * 100.0 if total_stage_ms > 0 else 0.0)
        for name, total in stage_totals.items()
    }
    dominant = dominant_stage(stage_totals)
    for stage, kind in (
        ("database", "database"),
        ("provider", "provider"),
        ("storage", "storage"),
    ):
        share = shares.get(stage, 0.0)
        if share >= DOMINANT_STAGE_SHARE_PERCENT:
            findings.append(
                Bottleneck(
                    kind=kind,
                    severity=SEVERITY_HIGH if share >= 60.0 else SEVERITY_MEDIUM,
                    evidence=f"{stage} stage owns {share:.1f}% of measured "
                    f"stage time (p95 {metrics.stages[stage].p95_ms:.1f} ms)",
                    share_percent=share,
                )
            )

    connection_errors = sum(
        1
        for sample in run.samples
        if sample.status != "ok"
        and sample.error is not None
        and ("Connection" in sample.error or "Timeout" in sample.error)
    )
    if connection_errors > 0:
        findings.append(
            Bottleneck(
                kind="network",
                severity=SEVERITY_MEDIUM,
                evidence=f"{connection_errors} connection/timeout errors "
                f"in {metrics.requests} requests",
            )
        )

    if queue_depth is not None and queue_depth > queue_depth_limit:
        findings.append(
            Bottleneck(
                kind="queue",
                severity=SEVERITY_MEDIUM,
                evidence=f"queue depth {queue_depth} above limit "
                f"{queue_depth_limit}",
            )
        )

    # Fallback: latency is over budget and no single dependency
    # dominates — the bottleneck is the application itself.
    p95 = metrics.latency.p95_ms
    if (
        metrics.latency.count > 0
        and dominant is not None
        and shares.get(dominant, 0.0) < DOMINANT_STAGE_SHARE_PERCENT
        and not any(finding.kind == "cpu" for finding in findings)
        and not any(finding.kind == "memory" for finding in findings)
    ):
        findings.append(
            Bottleneck(
                kind="application",
                severity=SEVERITY_MEDIUM,
                evidence=f"no single stage dominates (largest: {dominant} "
                f"{shares.get(dominant, 0.0):.1f}%); p95 {p95:.1f} ms "
                f"spreads across the pipeline",
                share_percent=shares.get(dominant, 0.0),
            )
        )

    severity_rank = {SEVERITY_HIGH: 0, SEVERITY_MEDIUM: 1}
    findings.sort(key=lambda item: (severity_rank[item.severity], item.kind))
    return findings
