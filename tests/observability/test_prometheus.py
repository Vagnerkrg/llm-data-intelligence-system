"""Tests for Prometheus exposition (issue #159)."""

from src.observability.services.prometheus import render_prometheus_text


def test_empty_snapshot_still_renders_all_metrics():
    text = render_prometheus_text(
        resources={"cpu_percent": 10.0, "memory_percent": 20.0, "disk_percent": 30.0},
        version="1.32.0",
    )
    assert "# HELP llm_executions_total" in text
    assert "# TYPE llm_executions_total counter" in text
    assert 'llm_executions_total{outcome="success"} 0.0' in text
    assert 'llm_executions_total{outcome="failure"} 0.0' in text
    assert "# HELP llm_execution_duration_seconds" in text
    assert "llm_process_cpu_percent 10.0" in text
    assert "llm_process_memory_percent 20.0" in text
    assert "llm_process_disk_percent 30.0" in text
    assert 'llm_build_info{version="1.32.0"} 1.0' in text


def test_counts_and_durations_are_rendered():
    text = render_prometheus_text(
        executions_successful=7,
        executions_failed=3,
        durations_seconds=[0.1, 0.5, 2.0],
        resources={"cpu_percent": 0.0, "memory_percent": 0.0, "disk_percent": 0.0},
    )
    assert 'llm_executions_total{outcome="success"} 7.0' in text
    assert 'llm_executions_total{outcome="failure"} 3.0' in text
    assert "llm_execution_duration_seconds_count 3.0" in text
    assert "llm_execution_duration_seconds_sum 2.6" in text


def test_histogram_buckets_cover_slow_executions():
    text = render_prometheus_text(
        durations_seconds=[90.0],
        resources={"cpu_percent": 0.0, "memory_percent": 0.0, "disk_percent": 0.0},
    )
    assert 'llm_execution_duration_seconds_bucket{le="60.0"} 0.0' in text
    assert 'llm_execution_duration_seconds_bucket{le="+Inf"} 1.0' in text


def test_each_render_is_independent():
    first = render_prometheus_text(
        executions_successful=5,
        resources={"cpu_percent": 0.0, "memory_percent": 0.0, "disk_percent": 0.0},
    )
    second = render_prometheus_text(
        resources={"cpu_percent": 0.0, "memory_percent": 0.0, "disk_percent": 0.0},
    )
    assert 'llm_executions_total{outcome="success"} 5.0' in first
    assert 'llm_executions_total{outcome="success"} 0.0' in second
