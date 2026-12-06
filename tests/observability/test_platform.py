"""Tests for the observability platform facade (issue #159)."""

from datetime import datetime, timedelta, timezone

import pytest

from src.observability.services.config import ObservabilityConfig
from src.observability.services.platform import ObservabilityPlatform


@pytest.fixture(autouse=True)
def _stable_resources(monkeypatch):
    """Pin host resource readings so alert tests are deterministic.

    The platform reads real CPU/memory/disk via psutil; under load
    (for example during the full suite) a spike would fire the
    resource rules and make error-rate assertions flaky. The
    resource rules themselves are covered in test_alerting.py with
    explicit signals.
    """
    monkeypatch.setattr(
        "src.observability.services.platform.resource_snapshot",
        lambda: {
            "cpu_percent": 10.0,
            "memory_percent": 20.0,
            "disk_percent": 30.0,
        },
    )
    monkeypatch.setattr(
        "src.observability.services.health.process_resources_check",
        lambda: (True, "cpu=10.0% memory=20.0% disk=30.0%"),
    )


def _platform() -> ObservabilityPlatform:
    return ObservabilityPlatform()


def _record(platform, n_good, n_bad, duration_ms=100.0):
    for index in range(n_good):
        platform.record_execution(
            f"exec-good-{index}", success=True, duration_ms=duration_ms
        )
    for index in range(n_bad):
        platform.record_execution(
            f"exec-bad-{index}", success=False, duration_ms=duration_ms
        )


def test_empty_platform_reports_no_samples_and_no_sli():
    platform = _platform()
    assert platform.sample_count() == 0
    assert platform.execution_samples() == []
    for report in platform.slo_report():
        assert report.sli is None
        assert report.samples == 0
        assert report.met is False


def test_record_execution_feeds_slos_and_signals():
    platform = _platform()
    platform.record_execution("exec-1", success=True, duration_ms=100.0)
    platform.record_execution("exec-2", success=False, duration_ms=5000.0)
    assert platform.sample_count() == 2
    signals = platform.signals()
    assert signals.error_rate == pytest.approx(0.5)
    assert signals.p95_latency_ms == pytest.approx(5000.0)
    success = [
        report
        for report in platform.slo_report()
        if report.slo_key == "execution_success"
    ][0]
    assert success.sli == pytest.approx(0.5)
    assert success.met is False


def test_evaluate_alerts_reports_high_error_rate():
    platform = _platform()
    _record(platform, 19, 1)
    # 1/20 = 5% — at the threshold, not above it.
    assert platform.evaluate_alerts() == []
    _record(platform, 0, 10)
    firing = platform.evaluate_alerts()
    assert {alert.rule_key for alert in firing} == {"high_error_rate"}


def test_evaluate_alerts_sees_dependency_state():
    platform = _platform()
    platform.record_execution("exec-1", success=True, duration_ms=100.0)
    platform.health_checker.register(
        "cache", lambda: (False, "connection refused")
    )
    firing = platform.evaluate_alerts()
    assert {alert.rule_key for alert in firing} == {
        "dependency_failure",
        "cache_failure",
    }


def test_cost_report_flows_through_the_platform():
    platform = _platform()
    platform.record_cost("logs", 100, unit_price=0.01)
    report = platform.cost_report()
    assert report["total_cost"] == pytest.approx(1.0)
    assert report["signals"]["logs"]["cost"] == pytest.approx(1.0)


def test_budget_warning_flows_through_the_platform():
    platform = _platform()
    platform.set_cost_budget(1.0)
    platform.record_cost("logs", 9, unit_price=0.1)
    assert platform.cost_report()["budget_warning"] is True


def test_readiness_degraded_when_a_dependency_is_down():
    platform = _platform()
    platform.health_checker.register(
        "database", lambda: (False, "connection refused")
    )
    report = platform.readiness()
    assert report["status"] == "degraded"
    by_name = {
        entry["name"]: entry for entry in report["dependencies"]
    }
    assert by_name["database"]["ok"] is False
    assert by_name["process"]["ok"] is True


def test_release_monitor_records_markers():
    from src.observability.services.regression import ReleaseMarker

    platform = _platform()
    marker = ReleaseMarker(
        artifact_tag="sha-1",
        environment="staging",
        deployed_at=datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc),
    )
    platform.record_deployment(marker)
    assert platform.release_monitor.markers() == [marker]


def test_regression_report_detects_bad_release():
    from src.observability.services.regression import MetricWindow

    platform = _platform()
    report = platform.evaluate_release(
        MetricWindow(error_rate=0.01, p95_latency_ms=500.0, sample_count=100),
        MetricWindow(error_rate=0.10, p95_latency_ms=500.0, sample_count=100),
    )
    assert report.regressed is True
    assert report.error_rate_regression is True


def test_config_overrides_reach_the_slos():
    platform = ObservabilityPlatform(
        config=ObservabilityConfig(latency_target=0.5)
    )
    latency = [
        report
        for report in platform.slo_report()
        if report.slo_key == "latency"
    ][0]
    assert latency.target == 0.5


def test_retention_deletes_expired_traces():
    from src.observability.domain.enums import ExecutionStatus
    from src.observability.domain.models import ExecutionTrace

    now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    old = ExecutionTrace(
        execution_id="old",
        status=ExecutionStatus.COMPLETED,
        started_at=now - timedelta(days=40, hours=1),
        finished_at=now - timedelta(days=40),
    )

    class Repo:
        def __init__(self):
            self.traces = {"old": old}

        def list_traces(self, limit=None):
            return list(self.traces.values())

        def delete_trace(self, execution_id):
            return self.traces.pop(execution_id, None) is not None

    repo = Repo()
    platform = _platform()
    report = platform.enforce_retention(repo, now=now)
    assert report["traces"] == 1
    assert repo.traces == {}


def test_export_import_round_trips_traces(tmp_path):
    from src.observability.domain.enums import ExecutionStatus
    from src.observability.domain.models import ExecutionTrace

    class Repo:
        def __init__(self):
            self.traces = {}

        def list_traces(self, limit=None):
            return list(self.traces.values())

        def save_trace(self, trace):
            self.traces[trace.execution_id] = trace
            return trace

        def get_trace(self, execution_id):
            return self.traces.get(execution_id)

        def exists(self, execution_id):
            return execution_id in self.traces

    repo = Repo()
    repo.save_trace(
        ExecutionTrace(
            execution_id="a",
            status=ExecutionStatus.COMPLETED,
        )
    )
    platform = _platform()
    path = tmp_path / "backup.jsonl"
    assert platform.export_traces(repo, path).exported == 1

    restored = Repo()
    report = platform.import_traces(restored, path)
    assert report.exported == 1
    assert restored.exists("a")


def test_ship_log_file_forwards_lines(tmp_path):
    from src.observability.services.log_shipper import ListSink

    path = tmp_path / "app.log"
    path.write_text('{"event": "a"}\n', encoding="utf-8")
    sink = ListSink()
    report = _platform().ship_log_file(path, sink)
    assert report.shipped == 1
    assert sink.records[0]["event"] == "a"
