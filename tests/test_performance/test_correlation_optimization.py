"""Tests for capacity correlation and optimization decisions (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.correlation import CapacityInput, correlate
from src.performance.optimization import evaluate_optimization
from tests.test_performance.conftest import make_run


def _capacity(**overrides: object) -> CapacityInput:
    base = {
        "max_rps": 100.0,
        "max_concurrent": 50,
        "cpu_cores": 4,
        "memory_gb": 8.0,
    }
    base.update(overrides)
    return CapacityInput(**base)  # type: ignore[arg-type]


def test_correlation_under_utilized() -> None:
    run = make_run(durations=(10.0, 20.0, 30.0))
    correlation = correlate(run, _capacity())
    assert correlation.throughput_utilization_percent == pytest.approx(3.0)
    assert correlation.headroom_rps == pytest.approx(97.0)
    assert correlation.behaviour == "under-utilized"
    assert correlation.estimated_cost == 0.0
    assert correlation.estimated_saturation_rps is None
    assert any("two runs" in note for note in correlation.notes)


def test_correlation_over_capacity_on_errors() -> None:
    run = make_run(durations=(10.0, 20.0, 30.0), errors=1)
    correlation = correlate(run, _capacity())
    assert correlation.behaviour == "over-capacity"
    assert correlation.error_rate == pytest.approx(0.25)


def test_correlation_near_saturation() -> None:
    # 90 requests in 1 s -> 90 rps of a 100 rps capacity.
    run = make_run(durations=tuple(10.0 for _ in range(90)))
    correlation = correlate(run, _capacity())
    assert correlation.behaviour == "near-saturation"
    assert correlation.throughput_utilization_percent == pytest.approx(90.0)


def test_correlation_saturation_estimate_two_runs() -> None:
    first = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    second = make_run(durations=tuple(200.0 for _ in range(10)), run_id="run-0002")
    # first: 3 rps @ p95 100 ms; second: 10 rps @ p95 200 ms.
    # Line to 2000 ms: 3 + (2000-100)/((200-100)/(10-3)) = 3 + 1900/14.28 = 136 rps.
    correlation = correlate(second, _capacity(), other_runs_same_scenario=[first])
    assert correlation.estimated_saturation_rps == pytest.approx(136.0, rel=1e-2)


def test_correlation_capacity_is_declared() -> None:
    capacity = _capacity()
    assert capacity.declared is True
    assert capacity.to_dict()["declared"] is True


def test_optimization_improve() -> None:
    before = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    after = make_run(durations=(80.0, 80.0, 80.0), run_id="run-0002")
    evaluation = evaluate_optimization(before, after)
    assert evaluation.decision == "Improve"
    assert evaluation.latency_change_percent == pytest.approx(-0.2)


def test_optimization_neutral_small_change() -> None:
    before = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    after = make_run(durations=(95.0, 95.0, 95.0), run_id="run-0002")
    evaluation = evaluate_optimization(before, after)
    assert evaluation.decision == "Neutral"


def test_optimization_regress_latency_up() -> None:
    before = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    after = make_run(durations=(120.0, 120.0, 120.0), run_id="run-0002")
    evaluation = evaluate_optimization(before, after)
    assert evaluation.decision == "Regress"


def test_optimization_reject_error_over_budget() -> None:
    before = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    after = make_run(durations=(50.0, 50.0, 50.0), errors=1, run_id="run-0002")
    evaluation = evaluate_optimization(before, after)
    assert evaluation.decision == "Reject"
    assert any("reject" in reason for reason in evaluation.reasons)


def test_optimization_missing_samples_not_improve() -> None:
    before = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    after = make_run(durations=(), errors=0, run_id="run-0002")
    evaluation = evaluate_optimization(before, after)
    assert evaluation.decision == "Neutral"
    assert evaluation.latency_change_percent is None


def test_optimization_quality_drop_is_regress() -> None:
    before = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    after = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0002")
    evaluation = evaluate_optimization(
        before, after, quality_before=0.9, quality_after=0.7
    )
    assert evaluation.decision == "Regress"
    assert evaluation.quality_change == pytest.approx(-0.2)
