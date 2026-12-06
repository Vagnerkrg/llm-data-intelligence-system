"""Tests for dashboards as code (issue #159)."""

import json

import pytest

from src.observability.domain.enums import MetricName
from src.observability.services.dashboards import (
    get_dashboard,
    list_dashboards,
)


def test_catalog_has_all_ten_dashboards():
    dashboards = list_dashboards()
    assert {d.key for d in dashboards} == {
        "executive",
        "application",
        "api",
        "cognitive",
        "infrastructure",
        "database",
        "queue",
        "cache",
        "security",
        "cost",
    }


def test_every_dashboard_has_panels():
    for dashboard in list_dashboards():
        assert dashboard.title
        assert dashboard.description
        assert len(dashboard.panels) >= 2
        for panel in dashboard.panels:
            assert panel.title
            assert panel.metric
            assert panel.visualization in (
                "timeseries",
                "stat",
                "table",
                "gauge",
            )


def test_panels_reference_known_metrics_or_documented_signals():
    known = {metric.value for metric in MetricName}
    documented = {
        "llm_process_cpu_percent",
        "llm_process_memory_percent",
        "llm_process_disk_percent",
        "error_budget_remaining",
        "alerts_firing",
        "database_up",
        "database_errors_total",
        "queue_depth",
        "queue_failures_total",
        "cache_hit_rate",
        "cache_evictions_total",
        "security_denied_total",
        "audit_events_total",
        "monitoring_cost_total",
        "cost_budget_ratio",
        "logs_total",
    }
    for dashboard in list_dashboards():
        for panel in dashboard.panels:
            assert panel.metric in known or panel.metric in documented, (
                f"{dashboard.key}/{panel.title}: unknown metric "
                f"{panel.metric!r}"
            )


def test_dashboard_serializes_to_json():
    dashboard = get_dashboard("executive")
    payload = json.loads(dashboard.to_json())
    assert payload["key"] == "executive"
    assert len(payload["panels"]) == 3
    assert payload["panels"][0]["metric"] == "success_rate"


def test_get_dashboard_raises_for_unknown_key():
    with pytest.raises(ValueError):
        get_dashboard("nope")


def test_grafana_export_has_title_uid_and_targets():
    dashboard = get_dashboard("api")
    exported = dashboard.to_grafana_json()
    assert exported["title"] == "API Dashboard"
    assert exported["uid"] == "llm-api"
    assert "llm" in exported["tags"]
    assert len(exported["panels"]) == len(dashboard.panels)
    for panel in exported["panels"]:
        assert panel["targets"][0]["expr"]
        assert panel["type"] in ("timeseries", "stat", "table", "gauge")


def test_grafana_export_rejects_unknown_visualization():
    from src.observability.services.dashboards import Dashboard, Panel

    dashboard = Dashboard(
        key="bad",
        title="Bad",
        description="bad",
        panels=[
            Panel(
                title="Bad",
                metric="success_rate",
                visualization="pie",
                description="bad",
            )
        ],
    )
    with pytest.raises(ValueError):
        dashboard.to_grafana_json()
