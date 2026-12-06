"""Tests for performance alerts (V1.32 #151)."""

from __future__ import annotations

from src.performance.alerts import AlertManager, default_rules
from src.performance.config import load_performance_config
from tests.test_performance.conftest import make_run


def test_default_rules_are_the_six_from_the_issue() -> None:
    keys = [rule.key for rule in default_rules()]
    assert keys == [
        "latency",
        "throughput",
        "resource_saturation",
        "performance_regression",
        "provider_latency",
        "database_latency",
    ]


def test_latency_alert_fires_over_budget() -> None:
    manager = AlertManager()
    config = load_performance_config({})
    run = make_run(durations=(1000.0, 2000.0, 3000.0, 3000.0, 3000.0))
    fired = manager.evaluate(run, config)
    assert [alert.key for alert in fired] == ["latency"]
    assert fired[0].severity == "high"


def test_no_alert_without_samples() -> None:
    manager = AlertManager()
    config = load_performance_config({})
    run = make_run(durations=(), errors=0)
    assert manager.evaluate(run, config) == []


def test_throughput_alert_fires_below_floor() -> None:
    manager = AlertManager()
    config = load_performance_config({})
    # 1 request in 10 s -> 0.1 req/s, below the 1.0 floor.
    run = make_run(durations=(10.0,), duration=10.0)
    fired = manager.evaluate(run, config)
    assert any(alert.key == "throughput" for alert in fired)


def test_provider_and_database_latency_alerts() -> None:
    manager = AlertManager()
    config = load_performance_config({})
    run = make_run(
        durations=(100.0, 100.0, 100.0),
        stages={"provider": 1500.0, "database": 600.0},
    )
    fired = manager.evaluate(run, config)
    keys = {alert.key for alert in fired}
    assert "provider_latency" in keys
    assert "database_latency" in keys


def test_regression_alert_needs_baseline() -> None:
    manager = AlertManager()
    config = load_performance_config({})
    run = make_run(durations=(3000.0, 3000.0, 3000.0))
    fired = manager.evaluate(run, config)
    assert not any(alert.key == "performance_regression" for alert in fired)
    fired = manager.evaluate(
        run,
        config,
        baseline_p95_ms=1000.0,
        baseline_error_rate=0.0,
    )
    assert any(alert.key == "performance_regression" for alert in fired)


def test_alert_dedup_inside_cooldown() -> None:
    manager = AlertManager()
    config = load_performance_config({})
    run = make_run(durations=(3000.0, 3000.0, 3000.0))
    first = manager.evaluate(run, config)
    second = manager.evaluate(run, config)
    assert len(first) == 1
    assert second == []


def test_suppress_and_acknowledge() -> None:
    manager = AlertManager()
    config = load_performance_config({})
    run = make_run(durations=(3000.0, 3000.0, 3000.0))
    fired = manager.evaluate(run, config)
    assert len(manager.active_alerts()) == 1
    assert manager.acknowledge(fired[0].fingerprint) is True
    assert manager.active_alerts() == []
    assert manager.acknowledge("unknown") is False
    assert manager.suppress("latency") is True
    assert manager.suppress("unknown") is False
    assert manager.evaluate(run, config) == []
