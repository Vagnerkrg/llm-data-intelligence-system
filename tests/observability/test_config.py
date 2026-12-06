"""Tests for observability configuration (issue #159)."""

import pytest

from src.observability.services.config import ObservabilityConfig


def test_defaults_are_free_tier_friendly():
    config = ObservabilityConfig()
    assert config.latency_threshold_ms == 2000.0
    assert config.latency_target == 0.95
    assert config.error_rate_target == 0.99
    assert config.success_target == 0.99
    assert config.slo_window_days == 30
    assert config.monitoring_budget is None


def test_default_alert_thresholds():
    config = ObservabilityConfig()
    assert config.high_error_rate == 0.05
    assert config.high_latency_ms == 2000.0
    assert config.high_cpu_percent == 85.0
    assert config.high_memory_percent == 85.0
    assert config.storage_exhaustion_percent == 90.0
    assert config.cert_warning_days == 14
    assert config.security_denied_threshold == 10


def test_default_retention_windows():
    config = ObservabilityConfig()
    assert config.retention_days == {
        "logs": 30,
        "metrics": 90,
        "traces": 30,
        "alerts": 90,
        "audit": 365,
    }


def test_default_regression_thresholds():
    config = ObservabilityConfig()
    assert config.regression_min_samples == 30
    assert config.regression_error_rate_delta == 0.02
    assert config.regression_latency_ratio == 0.25


def test_explicit_values_override_defaults():
    config = ObservabilityConfig(
        latency_target=0.5,
        high_error_rate=0.10,
        monitoring_budget=25.5,
        retention_days={"logs": 7},
    )
    assert config.latency_target == 0.5
    assert config.high_error_rate == 0.10
    assert config.monitoring_budget == 25.5
    assert config.retention_days == {"logs": 7}


def test_config_is_frozen():
    from dataclasses import FrozenInstanceError

    config = ObservabilityConfig()
    with pytest.raises(FrozenInstanceError):
        config.latency_target = 0.5
