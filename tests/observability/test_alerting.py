"""Tests for the alert rules engine (issue #159)."""

from datetime import datetime, timedelta, timezone

import pytest

from src.observability.domain.enums import ErrorSeverity
from src.observability.services.alerting import (
    AlertManager,
    Signals,
    default_alert_rules,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def manager() -> AlertManager:
    """Create a fresh alert manager."""
    return AlertManager()


def _firing_keys(manager: AlertManager) -> set:
    """Return the rule keys of firing alerts."""
    return {alert.rule_key for alert in manager.firing_alerts()}


def test_default_catalog_has_all_thirteen_rules():
    rules = default_alert_rules()
    assert {rule.key for rule in rules} == {
        "high_error_rate",
        "high_latency",
        "service_down",
        "dependency_failure",
        "database_failure",
        "queue_failure",
        "cache_failure",
        "provider_failure",
        "high_cpu",
        "high_memory",
        "storage_exhaustion",
        "certificate_expiration",
        "security_alert",
    }
    for rule in rules:
        assert rule.owner
        assert rule.runbook
        assert isinstance(rule.severity, ErrorSeverity)


def test_healthy_signals_fire_nothing(manager: AlertManager):
    alerts = manager.evaluate(Signals(), now=NOW)
    assert alerts == []


def test_high_error_rate_fires(manager: AlertManager):
    manager.evaluate(Signals(error_rate=0.10), now=NOW)
    assert _firing_keys(manager) == {"high_error_rate"}
    alert = manager.firing_alerts()[0]
    assert alert.severity == ErrorSeverity.CRITICAL
    assert alert.last_value == pytest.approx(0.10)


def test_high_latency_fires(manager: AlertManager):
    manager.evaluate(Signals(p95_latency_ms=5000.0), now=NOW)
    assert _firing_keys(manager) == {"high_latency"}


def test_service_down_fires(manager: AlertManager):
    manager.evaluate(Signals(service_up=False), now=NOW)
    assert _firing_keys(manager) == {"service_down"}


def test_dependency_rules_fire_only_for_registered_dependencies(
    manager: AlertManager,
):
    # No dependency data: no dependency rule fires.
    manager.evaluate(Signals(), now=NOW)
    assert _firing_keys(manager) == set()
    # One dependency down: generic + specific rules fire.
    manager.evaluate(
        Signals(dependencies={"database": False, "queue": True}),
        now=NOW,
    )
    assert _firing_keys(manager) == {
        "dependency_failure",
        "database_failure",
    }


def test_resource_rules_fire(manager: AlertManager):
    manager.evaluate(
        Signals(cpu_percent=95.0, memory_percent=95.0, disk_percent=95.0),
        now=NOW,
    )
    assert _firing_keys(manager) == {
        "high_cpu",
        "high_memory",
        "storage_exhaustion",
    }


def test_certificate_and_security_rules_fire(manager: AlertManager):
    manager.evaluate(
        Signals(cert_days_left=5, security_denied_count=25),
        now=NOW,
    )
    assert _firing_keys(manager) == {
        "certificate_expiration",
        "security_alert",
    }


def test_certificate_rule_skips_without_data(manager: AlertManager):
    manager.evaluate(Signals(cert_days_left=None), now=NOW)
    assert "certificate_expiration" not in _firing_keys(manager)


def test_alert_resolves_when_condition_clears(manager: AlertManager):
    manager.evaluate(Signals(error_rate=0.10), now=NOW)
    assert len(manager.firing_alerts()) == 1
    manager.evaluate(Signals(error_rate=0.0), now=NOW + timedelta(minutes=5))
    assert manager.firing_alerts() == []
    resolved = manager.resolved_alerts()
    assert len(resolved) == 1
    assert resolved[0].state == "resolved"
    assert resolved[0].rule_key == "high_error_rate"


def test_deduplication_keeps_one_alert(manager: AlertManager):
    first = manager.evaluate(Signals(error_rate=0.10), now=NOW)
    second = manager.evaluate(
        Signals(error_rate=0.20), now=NOW + timedelta(minutes=1)
    )
    assert len(first) == 1
    assert len(second) == 1
    assert first[0].fingerprint == second[0].fingerprint
    assert first[0].started_at == second[0].started_at
    assert second[0].last_value == pytest.approx(0.20)


def test_suppression_silences_a_rule(manager: AlertManager):
    until = manager.suppress("high_error_rate", 30, now=NOW)
    assert until == NOW + timedelta(minutes=30)
    manager.evaluate(Signals(error_rate=0.10), now=NOW + timedelta(minutes=1))
    assert _firing_keys(manager) == set()
    # After the deadline the rule fires again.
    manager.evaluate(
        Signals(error_rate=0.10), now=NOW + timedelta(minutes=31)
    )
    assert _firing_keys(manager) == {"high_error_rate"}


def test_suppression_of_unknown_rule_raises(manager: AlertManager):
    with pytest.raises(ValueError):
        manager.suppress("nope", 10, now=NOW)
    with pytest.raises(ValueError):
        manager.suppress("high_error_rate", 0, now=NOW)


def test_suppression_resolves_a_firing_alert(manager: AlertManager):
    manager.evaluate(Signals(error_rate=0.10), now=NOW)
    assert len(manager.firing_alerts()) == 1
    manager.suppress("high_error_rate", 30, now=NOW)
    manager.evaluate(Signals(error_rate=0.10), now=NOW + timedelta(minutes=1))
    assert manager.firing_alerts() == []
    assert len(manager.resolved_alerts()) == 1


def test_acknowledge_marks_the_alert(manager: AlertManager):
    manager.evaluate(Signals(error_rate=0.10), now=NOW)
    alert = manager.firing_alerts()[0]
    assert manager.acknowledge(alert.fingerprint) is True
    assert manager.firing_alerts()[0].acknowledged is True
    assert manager.acknowledge("missing") is False


def test_correlation_groups_alerts_by_dependency(manager: AlertManager):
    manager.evaluate(
        Signals(
            dependencies={"database": False},
            correlation_id="corr-1",
        ),
        now=NOW,
    )
    incidents = manager.correlate()
    assert len(incidents) == 1
    assert incidents[0].key == "corr-1"
    assert incidents[0].rule_keys == [
        "database_failure",
        "dependency_failure",
    ]
    assert incidents[0].alert_count == 2
    assert incidents[0].severity == ErrorSeverity.CRITICAL


def test_correlation_groups_by_dependency_without_correlation_id(
    manager: AlertManager,
):
    manager.evaluate(Signals(dependencies={"cache": False}), now=NOW)
    incidents = manager.correlate()
    # No correlation id: the generic rule groups under "any" and the
    # cache rule under its own dependency.
    assert {incident.key for incident in incidents} == {"any", "cache"}
    by_key = {incident.key: incident for incident in incidents}
    assert by_key["any"].rule_keys == ["dependency_failure"]
    assert by_key["cache"].rule_keys == ["cache_failure"]


def test_firing_alerts_sorted_by_severity(manager: AlertManager):
    manager.evaluate(
        Signals(error_rate=0.10, cpu_percent=95.0),
        now=NOW,
    )
    firing = manager.firing_alerts()
    assert firing[0].severity == ErrorSeverity.CRITICAL
    assert firing[1].severity == ErrorSeverity.WARNING


def test_unknown_signal_raises():
    from src.observability.services.alerting import _signal_value

    with pytest.raises(ValueError):
        _signal_value(Signals(), "nope")
