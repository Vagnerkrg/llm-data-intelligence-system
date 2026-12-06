"""Tests for performance reports and the dashboard (V1.32 #151)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.performance.dashboard import build_dashboard
from src.performance.reports import REPORT_NAMES, generate_report
from tests.test_performance.conftest import make_run

# The fixture runs finished on 2026-01-01; reports use "now" by
# default, so periodic tests pin the reference time near the runs.
REFERENCE_NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_report_names_are_the_seven_from_the_issue() -> None:
    assert REPORT_NAMES == (
        "daily",
        "weekly",
        "monthly",
        "load-test",
        "stress-test",
        "performance-regression",
        "optimization",
    )


def test_report_unknown_name() -> None:
    with pytest.raises(ValueError):
        generate_report("nope", [])


def test_periodic_report_insufficient_data() -> None:
    report = generate_report("daily", [])
    assert report["insufficient_data"] is True
    assert report["aggregate"]["runs"] == 0


def test_periodic_report_aggregates_runs() -> None:
    runs = [
        make_run(durations=(10.0, 20.0, 30.0), run_id="run-0001"),
        make_run(durations=(40.0, 50.0, 60.0), run_id="run-0002"),
    ]
    report = generate_report("daily", runs, now=REFERENCE_NOW)
    assert report["insufficient_data"] is False
    assert report["aggregate"]["runs"] == 2
    assert report["aggregate"]["requests"] == 6
    assert report["aggregate"]["worst_p95_ms"] == 60.0


def test_load_test_report_only_load_runs() -> None:
    runs = [
        make_run(durations=(10.0, 20.0), kind="load", run_id="run-0001"),
        make_run(
            durations=(10.0, 20.0),
            kind="stress",
            scenario_name="stress",
            run_id="run-0002",
        ),
    ]
    report = generate_report("load-test", runs)
    assert len(report["runs"]) == 1
    assert report["runs"][0]["run_id"] == "run-0001"


def test_stress_report_only_stress_kinds() -> None:
    runs = [
        make_run(
            durations=(10.0, 20.0),
            kind="stress",
            scenario_name="stress",
            run_id="run-0001",
        ),
        make_run(
            durations=(10.0, 20.0),
            kind="spike",
            scenario_name="spike",
            run_id="run-0002",
        ),
        make_run(durations=(10.0, 20.0), kind="load", run_id="run-0003"),
    ]
    report = generate_report("stress-test", runs)
    assert {item["run_id"] for item in report["runs"]} == {
        "run-0001",
        "run-0002",
    }


def test_regression_report_lists_flagged_runs() -> None:
    runs = [
        make_run(durations=(10.0, 20.0), run_id="run-0001"),
        make_run(durations=(3000.0, 3000.0), run_id="run-0002"),
    ]
    report = generate_report(
        "performance-regression", runs, regression_run_ids=["run-0002"]
    )
    assert report["insufficient_data"] is False
    assert report["runs"] == ["run-0002"]


def test_optimization_report_empty_without_evaluations() -> None:
    report = generate_report("optimization", [])
    assert report["insufficient_data"] is True
    assert report["evaluations"] == []


def test_dashboard_empty() -> None:
    dashboard = build_dashboard([])
    assert dashboard["runs_considered"] == 0
    assert dashboard["latest_run_id"] is None
    assert dashboard["latency"]["p95_ms"] is None
    assert dashboard["bottlenecks"] == []
    assert dashboard["regressions"] == []


def test_dashboard_latest_run() -> None:
    runs = [
        make_run(durations=(10.0, 20.0, 30.0), run_id="run-0001"),
        make_run(
            durations=(40.0, 50.0, 60.0),
            run_id="run-0002",
            stages={"database": 55.0, "provider": 5.0},
        ),
    ]
    dashboard = build_dashboard(runs, regression_run_ids=["run-0002"])
    assert dashboard["runs_considered"] == 2
    assert dashboard["latest_run_id"] == "run-0002"
    assert dashboard["latency"]["p95_ms"] == 60.0
    assert dashboard["throughput_rps"] == pytest.approx(3.0)
    assert dashboard["database_latency_p95_ms"] == 55.0
    assert dashboard["provider_latency_p95_ms"] == 5.0
    assert dashboard["cognitive_latency_p95_ms"] is None
    assert dashboard["regressions"] == ["run-0002"]
    assert [item["kind"] for item in dashboard["bottlenecks"]] == ["database"]
