"""Quality rounds and regression gate (issue #242).

Builds on the #216 harness: repeatable rounds over versioned cases,
an explicit minimum target (configuration approved by the owner, never
invented here), per-round reports, and regression detection between
rounds. Without measured samples the verdict is insufficient_data --
quality is never declared without measurement, and lowering the target
requires a recorded reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.quality.answer_evaluation import EvalCase, evaluate_run

ROUND_VERDICTS = ("insufficient_data", "below_target", "meets_target")


@dataclass(frozen=True)
class QualityTarget:
    """Minimum mean score; value is explicit, owner-approved config."""

    minimum: float
    approved_by_owner: bool = False

    def __post_init__(self) -> None:
        if not 0.0 <= self.minimum <= 1.0:
            raise ValueError("minimum must be between 0 and 1")


@dataclass
class QualityRound:
    round_id: str
    dataset_version: str
    report: dict = field(default_factory=dict)

    @property
    def mean_score(self) -> float | None:
        return self.report.get("mean_score")

    @property
    def samples(self) -> int:
        return int(self.report.get("samples", 0))


def run_round(
    round_id: str,
    dataset_version: str,
    cases: tuple[EvalCase, ...],
    answers: dict[str, tuple[str, list[str]]],
    *,
    target: QualityTarget,
) -> QualityRound:
    """Run one repeatable round; unapproved target cannot pass a gate."""
    report = evaluate_run(cases, answers, target=target.minimum)
    report["round_id"] = round_id
    report["dataset_version"] = dataset_version
    report["target_approved"] = target.approved_by_owner
    if report["verdict"] == "meets_target" and not target.approved_by_owner:
        report["verdict"] = "below_target"
        report["blocked_reason"] = "target_not_approved_by_owner"
    return QualityRound(round_id, dataset_version, report)


def detect_regression(
    previous: QualityRound,
    current: QualityRound,
    *,
    tolerance: float = 0.0,
) -> dict:
    """Compare rounds on the same dataset version only."""
    if tolerance < 0:
        raise ValueError("tolerance must be >= 0")
    if previous.dataset_version != current.dataset_version:
        return {"verdict": "insufficient_data", "reason": "dataset_version_changed"}
    if previous.mean_score is None or current.mean_score is None:
        return {"verdict": "insufficient_data", "reason": "missing_samples"}
    delta = round(current.mean_score - previous.mean_score, 4)
    return {
        "verdict": "regression" if delta < -tolerance else "no_regression",
        "delta": delta,
        "previous": previous.mean_score,
        "current": current.mean_score,
    }


def change_target(
    current: QualityTarget,
    new_minimum: float,
    *,
    reason: str,
    approved_by_owner: bool,
) -> QualityTarget:
    """Lowering the target requires a recorded reason + owner approval."""
    if new_minimum < current.minimum and not reason.strip():
        raise ValueError("lowering the target requires a recorded reason")
    if new_minimum < current.minimum and not approved_by_owner:
        raise ValueError("lowering the target requires owner approval")
    return QualityTarget(new_minimum, approved_by_owner=approved_by_owner)


def charging_gate(rounds: list[QualityRound], *, target: QualityTarget) -> dict:
    """Ready to charge only with a measured round meeting approved target."""
    measured = [r for r in rounds if r.samples > 0 and r.mean_score is not None]
    if not measured:
        return {"ready": False, "verdict": "insufficient_data", "samples": 0}
    latest = measured[-1]
    ready = (
        target.approved_by_owner
        and latest.mean_score is not None
        and latest.mean_score >= target.minimum
    )
    return {
        "ready": ready,
        "verdict": "meets_target" if ready else "below_target",
        "mean_score": latest.mean_score,
        "target": target.minimum,
        "samples": latest.samples,
        "round_id": latest.round_id,
    }
