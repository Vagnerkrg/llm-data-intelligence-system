"""Tests for SLOs, SLIs and error budgets (issue #159)."""

import pytest

from src.observability.services.config import ObservabilityConfig
from src.observability.services.slo import (
    ExecutionSample,
    SLO,
    default_slos,
    evaluate_slo,
    evaluate_slos,
    samples_from_traces,
)


def _samples(n_good: int, n_bad: int, duration_ms: float = 100.0):
    """Build samples with good and bad executions."""
    samples = [
        ExecutionSample(duration_ms=duration_ms, success=True)
        for _ in range(n_good)
    ]
    samples += [
        ExecutionSample(duration_ms=duration_ms, success=False)
        for _ in range(n_bad)
    ]
    return samples


def test_default_slos_cover_latency_error_rate_and_success():
    slos = default_slos()
    assert {slo.key for slo in slos} == {
        "latency",
        "error_rate",
        "execution_success",
    }
    for slo in slos:
        assert 0.0 < slo.target <= 1.0
        assert slo.window_days == 30


def test_sli_is_none_without_samples():
    slos = default_slos()
    for slo in slos:
        report = evaluate_slo([], slo)
        assert report.sli is None
        assert report.samples == 0
        assert report.met is False


def test_latency_sli_counts_samples_under_threshold():
    slo = default_slos()[0]
    assert slo.key == "latency"
    samples = [
        ExecutionSample(duration_ms=100.0, success=True),
        ExecutionSample(duration_ms=500.0, success=True),
        ExecutionSample(duration_ms=5000.0, success=True),
    ]
    report = evaluate_slo(samples, slo)
    assert report.sli == pytest.approx(2 / 3)
    assert report.samples == 3


def test_success_sli_counts_successful_executions():
    slo = [s for s in default_slos() if s.key == "execution_success"][0]
    report = evaluate_slo(_samples(9, 1), slo)
    assert report.sli == pytest.approx(0.9)
    assert report.met is False  # target is 0.99
    report = evaluate_slo(_samples(99, 1), slo)
    assert report.sli == pytest.approx(0.99)
    assert report.met is True


def test_error_budget_is_consumed_by_failures():
    slo = [s for s in default_slos() if s.key == "execution_success"][0]
    # 100 samples, target 0.99 -> budget of 1 bad execution.
    report = evaluate_slo(_samples(99, 1), slo)
    assert report.error_budget_total == 1
    assert report.error_budget_consumed == 1
    assert report.error_budget_remaining == 0
    assert report.burn_rate == pytest.approx(1.0)
    report = evaluate_slo(_samples(98, 2), slo)
    assert report.error_budget_remaining == -1
    assert report.met is False


def test_error_budget_is_full_without_failures():
    slo = [s for s in default_slos() if s.key == "execution_success"][0]
    report = evaluate_slo(_samples(50, 0), slo)
    assert report.error_budget_total == 0  # (1 - 0.99) * 50 < 1
    assert report.error_budget_remaining == 0
    assert report.burn_rate is None


def test_invalid_target_raises():
    slo = SLO(
        key="bad",
        name="Bad",
        description="bad",
        target=1.5,
        window_days=30,
        indicator="execution_success",
    )
    with pytest.raises(ValueError):
        evaluate_slo(_samples(1, 0), slo)


def test_unknown_indicator_raises():
    slo = SLO(
        key="bad",
        name="Bad",
        description="bad",
        target=0.9,
        window_days=30,
        indicator="nope",
    )
    with pytest.raises(ValueError):
        evaluate_slo(_samples(1, 0), slo)


def test_latency_slo_without_threshold_raises():
    slo = SLO(
        key="latency",
        name="Latency",
        description="latency",
        target=0.95,
        window_days=30,
        indicator="latency",
    )
    with pytest.raises(ValueError):
        evaluate_slo(_samples(1, 0), slo)


def test_evaluate_slos_returns_one_report_per_slo():
    reports = evaluate_slos(_samples(10, 0))
    assert len(reports) == 3
    assert {report.slo_key for report in reports} == {
        "latency",
        "error_rate",
        "execution_success",
    }


def test_config_overrides_slo_targets():
    config = ObservabilityConfig(latency_target=0.5)
    slos = default_slos(config)
    latency = [s for s in slos if s.key == "latency"][0]
    assert latency.target == 0.5


def test_samples_from_traces_skips_unfinished():
    from datetime import datetime, timezone

    from src.observability.domain.enums import ExecutionStatus
    from src.observability.domain.models import ExecutionTrace

    finished = ExecutionTrace(
        execution_id="exec-1",
        status=ExecutionStatus.COMPLETED,
        started_at=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
        finished_at=datetime(2026, 12, 5, 10, 0, 1, tzinfo=timezone.utc),
    )
    unfinished = ExecutionTrace(
        execution_id="exec-2",
        status=ExecutionStatus.RUNNING,
        started_at=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
    )
    samples = samples_from_traces([finished, unfinished])
    assert len(samples) == 1
    assert samples[0].duration_ms == pytest.approx(1000.0)
    assert samples[0].success is True
