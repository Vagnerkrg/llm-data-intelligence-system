"""Performance reports (V1.32 #151).

Seven reports, one per name the issue lists: daily, weekly,
monthly, load-test, stress-test, performance-regression and
optimization. Every report is built from the runs the platform
actually recorded; a report with no runs in its window says
``insufficient_data: true`` and reports nothing else — a report
never invents a latency it did not measure.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from src.performance.harness import LoadRun

REPORT_DAILY = "daily"
REPORT_WEEKLY = "weekly"
REPORT_MONTHLY = "monthly"
REPORT_LOAD_TEST = "load-test"
REPORT_STRESS_TEST = "stress-test"
REPORT_REGRESSION = "performance-regression"
REPORT_OPTIMIZATION = "optimization"

REPORT_NAMES = (
    REPORT_DAILY,
    REPORT_WEEKLY,
    REPORT_MONTHLY,
    REPORT_LOAD_TEST,
    REPORT_STRESS_TEST,
    REPORT_REGRESSION,
    REPORT_OPTIMIZATION,
)

# Window per periodic report, in days.
REPORT_WINDOWS_DAYS = {
    REPORT_DAILY: 1,
    REPORT_WEEKLY: 7,
    REPORT_MONTHLY: 30,
}


def _parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _runs_in_window(
    runs: list[LoadRun], *, days: int, now: datetime | None = None
) -> list[LoadRun]:
    reference = now or datetime.now(timezone.utc)
    start = reference - timedelta(days=days)
    selected: list[LoadRun] = []
    for run in runs:
        finished = _parse_time(run.finished_at)
        if finished is not None and finished >= start:
            selected.append(run)
    return selected


def _aggregate(
    runs: list[LoadRun],
    *,
    gate_verdicts: dict[str, str] | None = None,
) -> dict[str, object]:
    """Aggregate metrics across runs (empty input -> zeros, never None)."""
    verdicts = gate_verdicts or {}
    if not runs:
        return {
            "runs": 0,
            "requests": 0,
            "errors": 0,
            "error_rate": 0.0,
            "mean_throughput_rps": 0.0,
            "mean_p95_ms": 0.0,
            "worst_p95_ms": 0.0,
            "gate_failures": 0,
        }
    requests = sum(run.metrics.requests for run in runs)
    errors = sum(run.metrics.errors for run in runs)
    p95_values = [
        run.metrics.latency.p95_ms for run in runs if run.metrics.latency.count > 0
    ]
    return {
        "runs": len(runs),
        "requests": requests,
        "errors": errors,
        "error_rate": (errors / requests) if requests else 0.0,
        "mean_throughput_rps": sum(run.metrics.throughput_rps for run in runs)
        / len(runs),
        "mean_p95_ms": (sum(p95_values) / len(p95_values)) if p95_values else 0.0,
        "worst_p95_ms": max(p95_values) if p95_values else 0.0,
        "gate_failures": sum(1 for run in runs if verdicts.get(run.run_id) == "FAIL"),
    }


def generate_report(
    name: str,
    runs: list[LoadRun],
    *,
    gate_verdicts: dict[str, str] | None = None,
    regression_run_ids: list[str] | None = None,
    optimizations: list[dict[str, object]] | None = None,
    now: datetime | None = None,
) -> dict[str, object]:
    """Build report ``name`` from ``runs``.

    ``gate_verdicts`` maps run ids to their gate verdicts (the
    platform passes them in); ``regression_run_ids`` lists the runs
    flagged as regressions; ``optimizations`` lists recorded
    before/after evaluations. Unknown names raise ``ValueError``.
    """
    if name not in REPORT_NAMES:
        raise ValueError(f"unknown report {name!r}; expected one of {REPORT_NAMES}")

    reference = now or datetime.now(timezone.utc)
    verdicts = gate_verdicts or {}

    if name in REPORT_WINDOWS_DAYS:
        window_runs = _runs_in_window(
            runs, days=REPORT_WINDOWS_DAYS[name], now=reference
        )
        aggregate = _aggregate(window_runs, gate_verdicts=verdicts)
        return {
            "name": name,
            "generated_at": reference.isoformat(),
            "window_days": REPORT_WINDOWS_DAYS[name],
            "insufficient_data": len(window_runs) == 0,
            "aggregate": aggregate,
            "runs": [run.run_id for run in window_runs],
        }

    if name == REPORT_LOAD_TEST:
        load_runs = [run for run in runs if run.scenario.kind in ("load", "gate")]
        return {
            "name": name,
            "generated_at": reference.isoformat(),
            "insufficient_data": len(load_runs) == 0,
            "aggregate": _aggregate(load_runs, gate_verdicts=verdicts),
            "runs": [run.to_dict() for run in load_runs],
        }

    if name == REPORT_STRESS_TEST:
        stress_runs = [
            run for run in runs if run.scenario.kind in ("stress", "spike", "endurance")
        ]
        return {
            "name": name,
            "generated_at": reference.isoformat(),
            "insufficient_data": len(stress_runs) == 0,
            "aggregate": _aggregate(stress_runs, gate_verdicts=verdicts),
            "runs": [run.to_dict() for run in stress_runs],
        }

    if name == REPORT_REGRESSION:
        flagged = regression_run_ids or []
        flagged_runs = [run for run in runs if run.run_id in flagged]
        return {
            "name": name,
            "generated_at": reference.isoformat(),
            "insufficient_data": len(flagged_runs) == 0,
            "aggregate": _aggregate(flagged_runs, gate_verdicts=verdicts),
            "runs": [run.run_id for run in flagged_runs],
        }

    # REPORT_OPTIMIZATION
    evaluations = optimizations or []
    return {
        "name": name,
        "generated_at": reference.isoformat(),
        "insufficient_data": len(evaluations) == 0,
        "evaluations": evaluations,
    }
