"""Tests for release monitoring and regression detection (issue #159)."""

from datetime import datetime, timezone

from src.observability.services.regression import (
    MetricWindow,
    ReleaseMarker,
    ReleaseMonitor,
    detect_regression,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def _window(error_rate, p95, samples=100):
    """Build a metric window."""
    return MetricWindow(
        error_rate=error_rate,
        p95_latency_ms=p95,
        sample_count=samples,
    )


def test_no_regression_when_windows_are_similar():
    report = detect_regression(_window(0.01, 500.0), _window(0.01, 520.0))
    assert report.regressed is False
    assert report.inconclusive is False
    assert "No regression" in report.recommendation


def test_error_rate_regression_is_flagged():
    report = detect_regression(_window(0.01, 500.0), _window(0.05, 500.0))
    assert report.regressed is True
    assert report.error_rate_regression is True
    assert report.latency_regression is False
    assert "error rate rose" in report.recommendation
    assert "rolling back" in report.recommendation


def test_latency_regression_is_flagged():
    report = detect_regression(_window(0.01, 500.0), _window(0.01, 800.0))
    assert report.regressed is True
    assert report.latency_regression is True
    assert report.error_rate_regression is False


def test_small_changes_do_not_flag_regression():
    # +0.005 error rate (limit 0.02) and +10% latency (limit 25%).
    report = detect_regression(_window(0.01, 500.0), _window(0.015, 550.0))
    assert report.regressed is False


def test_too_few_samples_is_inconclusive():
    report = detect_regression(
        _window(0.01, 500.0, samples=5),
        _window(0.50, 9000.0, samples=5),
    )
    assert report.regressed is False
    assert report.inconclusive is True
    assert "Not enough samples" in report.recommendation


def test_custom_thresholds_are_respected():
    report = detect_regression(
        _window(0.01, 500.0),
        _window(0.05, 500.0),
        error_rate_delta=0.10,
    )
    assert report.regressed is False


def test_release_monitor_records_and_judges_markers():
    monitor = ReleaseMonitor()
    marker = ReleaseMarker(
        artifact_tag="abc123",
        environment="staging",
        deployed_at=NOW,
    )
    monitor.record_deployment(marker)
    assert monitor.markers() == [marker]
    report = monitor.evaluate(
        marker, _window(0.01, 500.0), _window(0.01, 510.0)
    )
    assert report.regressed is False
