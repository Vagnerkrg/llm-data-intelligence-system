"""Tests for baselines and gates (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.baselines import Baseline, BaselineStore, compare_to_baseline
from src.performance.config import load_performance_config
from src.performance.gates import evaluate_gate
from tests.test_performance.conftest import make_run


def test_baseline_from_run_and_round_trip(tmp_path) -> None:
    store = BaselineStore(tmp_path)
    run = make_run(durations=(10.0, 20.0, 30.0))
    baseline = Baseline.from_run(run)
    assert baseline.scenario_name == "normal"
    assert baseline.p95_ms == 30.0
    assert baseline.throughput_rps == pytest.approx(3.0)
    store.save(baseline)
    loaded = store.load("normal")
    assert loaded == baseline
    assert store.load("missing") is None
    assert [item.scenario_name for item in store.list()] == ["normal"]


def test_baseline_store_sanitizes_names(tmp_path) -> None:
    store = BaselineStore(tmp_path)
    baseline = Baseline(
        scenario_name="../../evil",
        run_id="run-1",
        created_at="2026-01-01T00:00:00+00:00",
        p50_ms=1.0,
        p75_ms=1.0,
        p95_ms=1.0,
        p99_ms=1.0,
        throughput_rps=1.0,
        error_rate=0.0,
        requests=1,
    )
    path = store.save(baseline)
    assert ".." not in path.name
    assert store.load("../../evil") is not None


def test_compare_no_regression() -> None:
    run = make_run(durations=(10.0, 20.0, 30.0))
    baseline = Baseline.from_run(make_run(durations=(10.0, 20.0, 30.0)))
    comparison = compare_to_baseline(
        run,
        baseline,
        regression_latency_pct=0.25,
        regression_error_delta=0.02,
    )
    assert comparison.is_regression is False
    assert comparison.p95_change_percent == pytest.approx(0.0)
    assert comparison.reasons == []


def test_compare_latency_regression() -> None:
    run = make_run(durations=(40.0, 40.0, 40.0))
    baseline = Baseline.from_run(make_run(durations=(10.0, 20.0, 30.0)))
    comparison = compare_to_baseline(
        run,
        baseline,
        regression_latency_pct=0.25,
        regression_error_delta=0.02,
    )
    assert comparison.is_regression is True
    assert comparison.p95_change_percent == pytest.approx(33.333, rel=1e-3)
    assert any("p95" in reason for reason in comparison.reasons)


def test_compare_error_regression() -> None:
    run = make_run(durations=(10.0, 20.0, 30.0), errors=1)
    baseline = Baseline.from_run(make_run(durations=(10.0, 20.0, 30.0)))
    comparison = compare_to_baseline(
        run,
        baseline,
        regression_latency_pct=0.25,
        regression_error_delta=0.02,
    )
    assert comparison.is_regression is True
    assert any("error rate" in reason for reason in comparison.reasons)


def test_compare_missing_samples_is_not_regression() -> None:
    run = make_run(durations=(), errors=0)
    baseline = Baseline.from_run(make_run(durations=(10.0, 20.0, 30.0)))
    comparison = compare_to_baseline(
        run,
        baseline,
        regression_latency_pct=0.25,
        regression_error_delta=0.02,
    )
    assert comparison.p95_change_percent is None
    assert comparison.is_regression is False


def test_gate_pass_fast_run() -> None:
    config = load_performance_config({})
    run = make_run(durations=(10.0, 20.0, 30.0))
    result = evaluate_gate(run, config)
    assert result.verdict == "PASS"
    assert all(check.verdict == "PASS" for check in result.checks)


def test_gate_fail_slow_run() -> None:
    config = load_performance_config({})
    run = make_run(durations=(1000.0, 2000.0, 3000.0, 3000.0, 3000.0))
    result = evaluate_gate(run, config)
    assert result.verdict == "FAIL"
    latency = next(check for check in result.checks if check.name == "latency")
    assert latency.verdict == "FAIL"
    assert latency.observed == 3000.0


def test_gate_warning_near_budget() -> None:
    config = load_performance_config({})
    # p95 1800 ms: over 80% of the 2000 ms budget, under it.
    run = make_run(durations=(1700.0, 1800.0, 1800.0, 1800.0, 1800.0))
    result = evaluate_gate(run, config)
    assert result.verdict == "WARNING"
    latency = next(check for check in result.checks if check.name == "latency")
    assert latency.verdict == "WARNING"


def test_gate_fail_no_successful_samples() -> None:
    config = load_performance_config({})
    run = make_run(durations=(), errors=3)
    result = evaluate_gate(run, config)
    assert result.verdict == "FAIL"
    latency = next(check for check in result.checks if check.name == "latency")
    assert latency.observed is None


def test_gate_fail_error_rate() -> None:
    config = load_performance_config({})
    run = make_run(durations=(10.0, 20.0, 30.0), errors=1)
    result = evaluate_gate(run, config)
    assert result.verdict == "FAIL"
    error = next(check for check in result.checks if check.name == "error")
    assert error.verdict == "FAIL"


def test_gate_slo_check() -> None:
    config = load_performance_config({})
    # 4 of 5 samples under 2000 ms -> 80% < 95% SLO -> FAIL.
    run = make_run(durations=(10.0, 20.0, 30.0, 40.0, 5000.0))
    result = evaluate_gate(run, config)
    slo = next(check for check in result.checks if check.name == "slo")
    assert slo.verdict == "FAIL"
    assert slo.observed == pytest.approx(0.8)


def test_gate_missing_resource_snapshot_warns() -> None:
    config = load_performance_config({})
    run = make_run(durations=(10.0, 20.0, 30.0))
    # Strip the resource snapshot: the gate cannot validate resources.
    run.metrics = type(run.metrics)(
        requests=run.metrics.requests,
        errors=run.metrics.errors,
        error_rate=run.metrics.error_rate,
        throughput_rps=run.metrics.throughput_rps,
        duration_seconds=run.metrics.duration_seconds,
        concurrent_executions=run.metrics.concurrent_executions,
        latency=run.metrics.latency,
        stages=run.metrics.stages,
        resources_start=None,
        resources_end=None,
    )
    result = evaluate_gate(run, config)
    assert result.verdict == "WARNING"
    resource = next(check for check in result.checks if check.name == "resource")
    assert resource.verdict == "WARNING"
    assert resource.observed is None
