"""Tests for the performance platform facade (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.config import load_performance_config
from src.performance.harness import TargetResult, noop_target
from src.performance.platform import PerformancePlatform
from src.performance.scenarios import Scenario, preset
from tests.test_performance.conftest import make_run


def _platform(tmp_path, **overrides: object) -> PerformancePlatform:
    env = {"LLM_PERF_DATA_DIR": str(tmp_path)}
    env.update(overrides)  # type: ignore[arg-type]
    return PerformancePlatform(load_performance_config(env))


def test_platform_health_empty(tmp_path) -> None:
    platform = _platform(tmp_path)
    health = platform.health()
    assert health["status"] == "healthy"
    assert health["runs_recorded"] == 0
    assert health["last_run_id"] is None
    assert health["report_names"]


def test_platform_run_scenario_records_gate_and_audit(tmp_path) -> None:
    platform = _platform(tmp_path)
    scenario = Scenario(
        name="gate",
        kind="gate",
        virtual_users=1,
        duration_seconds=1,
        max_iterations=5,
    )
    run = platform.run_scenario(scenario, noop_target)
    assert run.metrics.requests == 5
    assert platform.gate_result(run.run_id) is not None
    assert platform.gate_result(run.run_id).verdict == "PASS"
    events = [item["event"] for item in platform.audit_log()]
    assert "llm.performance_run_started" in events
    assert "llm.performance_run_finished" in events
    assert "llm.performance_gate_evaluated" in events


def test_platform_rejects_scenario_over_caps(tmp_path) -> None:
    platform = _platform(tmp_path)
    scenario = Scenario(
        name="too-big",
        kind="load",
        virtual_users=500,
        duration_seconds=10,
    )
    with pytest.raises(ValueError, match="exceeds the cap"):
        platform.run_scenario(scenario, noop_target)


def test_platform_baseline_promote_and_compare(tmp_path) -> None:
    platform = _platform(tmp_path)
    scenario = Scenario(
        name="normal",
        kind="load",
        virtual_users=1,
        duration_seconds=1,
        max_iterations=3,
    )
    first = platform.run_scenario(scenario, noop_target)
    baseline = platform.promote_baseline("normal")
    assert baseline is not None
    assert baseline.run_id == first.run_id
    assert platform.promote_baseline("missing") is None
    assert [item.scenario_name for item in platform.baselines()] == ["normal"]
    # A slower second run is compared against the baseline.
    slow = platform.run_scenario(
        scenario,
        lambda: TargetResult(status="ok"),
        target_name="slow",
    )
    assert platform.comparison(slow.run_id) is not None


def test_platform_regression_detection(tmp_path) -> None:
    platform = _platform(tmp_path)
    fast = make_run(durations=(10.0, 20.0, 30.0), run_id="run-0001")
    platform.record_external_run(fast)
    platform.promote_baseline("normal")
    slow = make_run(durations=(40.0, 40.0, 40.0), run_id="run-0002")
    platform.record_external_run(slow)
    assert platform.regression_run_ids() == ["run-0002"]
    assert platform.comparison("run-0002").is_regression is True
    assert platform.comparison("run-0001") is None


def test_platform_dashboard_and_reports(tmp_path) -> None:
    platform = _platform(tmp_path)
    assert platform.dashboard()["runs_considered"] == 0
    assert platform.report("daily")["insufficient_data"] is True
    run = make_run()
    platform.record_external_run(run)
    dashboard = platform.dashboard()
    assert dashboard["runs_considered"] == 1
    assert dashboard["latest_run_id"] == run.run_id
    assert dashboard["latency"]["p95_ms"] == 50.0
    report = platform.report("load-test")
    assert report["insufficient_data"] is False


def test_platform_alerts_suppress_acknowledge(tmp_path) -> None:
    platform = _platform(tmp_path)
    slow = make_run(durations=(3000.0, 3000.0, 3000.0), run_id="run-0001")
    platform.record_external_run(slow)
    assert len(platform.active_alerts()) >= 1
    fingerprint = platform.active_alerts()[0].fingerprint
    assert platform.acknowledge_alert(fingerprint) is True
    assert platform.active_alerts() == []
    assert platform.suppress_alert_rule("latency") is True
    assert platform.suppress_alert_rule("unknown") is False


def test_platform_optimization_evaluation(tmp_path) -> None:
    platform = _platform(tmp_path)
    before = make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    after = make_run(durations=(80.0, 80.0, 80.0), run_id="run-0002")
    platform.record_external_run(before)
    platform.record_external_run(after)
    evaluation = platform.evaluate_optimization("run-0001", "run-0002")
    assert evaluation is not None
    assert evaluation.decision == "Improve"
    assert platform.evaluate_optimization("run-0001", "missing") is None
    assert len(platform.optimizations()) == 1


def test_platform_correlate(tmp_path) -> None:
    from src.performance.correlation import CapacityInput

    platform = _platform(tmp_path)
    run = make_run()
    platform.record_external_run(run)
    correlation = platform.correlate(
        run.run_id,
        CapacityInput(max_rps=100.0, max_concurrent=50, cpu_cores=4, memory_gb=8.0),
    )
    assert correlation is not None
    assert correlation.behaviour == "under-utilized"
    assert (
        platform.correlate(
            "missing",
            CapacityInput(max_rps=100.0, max_concurrent=50, cpu_cores=4, memory_gb=8.0),
        )
        is None
    )


def test_platform_export_import_round_trip(tmp_path) -> None:
    platform = _platform(tmp_path)
    platform.record_external_run(make_run(run_id="run-0001"))
    document = platform.export_runs()
    other = _platform(tmp_path / "other")
    imported, skipped = other.import_runs(document)
    assert (imported, skipped) == (1, 0)
    imported, skipped = other.import_runs(document)
    assert (imported, skipped) == (0, 1)
    assert other.get_run("run-0001") is not None
    assert other.get_run("missing") is None


def test_platform_persist_reloads_runs(tmp_path) -> None:
    platform = PerformancePlatform(
        load_performance_config({"LLM_PERF_DATA_DIR": str(tmp_path)}),
        persist=True,
    )
    scenario = Scenario(
        name="gate",
        kind="gate",
        virtual_users=1,
        duration_seconds=1,
        max_iterations=3,
    )
    run = platform.run_scenario(scenario, noop_target)
    reloaded = PerformancePlatform(
        load_performance_config({"LLM_PERF_DATA_DIR": str(tmp_path)}),
        persist=True,
    )
    assert reloaded.get_run(run.run_id) is not None
    assert reloaded.health()["runs_recorded"] == 1
