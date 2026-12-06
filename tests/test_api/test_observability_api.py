"""Tests for the observability API routes (issue #159)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.auth import ApiKey, verify_api_key
from src.api.dependencies import get_observability_platform
from src.api.rate_limit import reset_rate_limit_store
from src.api.routes_observability import router
from src.observability.services.platform import ObservabilityPlatform


@pytest.fixture(autouse=True)
def _stable_resources(monkeypatch):
    """Pin host resource readings so alert tests are deterministic.

    See tests/observability/test_platform.py: the platform reads
    real CPU/memory/disk via psutil, and a spike under load would
    fire the resource rules next to the error-rate rule.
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


def build_client(
    platform: ObservabilityPlatform,
    scope: str = "execute",
) -> TestClient:
    """Build an isolated API client with a fake platform."""
    reset_rate_limit_store()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_observability_platform] = (
        lambda: platform
    )
    app.dependency_overrides[verify_api_key] = lambda: ApiKey(
        scope=scope,
    )
    return TestClient(app)


def _record(platform, n_good, n_bad, duration_ms=100.0):
    for index in range(n_good):
        platform.record_execution(
            f"exec-good-{index}", success=True, duration_ms=duration_ms
        )
    for index in range(n_bad):
        platform.record_execution(
            f"exec-bad-{index}", success=False, duration_ms=duration_ms
        )


def test_metrics_endpoint_returns_prometheus_text():
    platform = ObservabilityPlatform()
    platform.record_execution("exec-1", success=True, duration_ms=100.0)
    platform.record_execution("exec-2", success=False, duration_ms=200.0)
    response = build_client(platform).get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert 'llm_executions_total{outcome="success"} 1.0' in response.text
    assert 'llm_executions_total{outcome="failure"} 1.0' in response.text


def test_ready_endpoint_is_public_and_structured():
    platform = ObservabilityPlatform()
    app = FastAPI()
    app.include_router(router)
    # No auth override: /ready must work without a key.
    response = TestClient(app).get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in ("ready", "degraded")
    assert "dependencies" in body


def test_slos_endpoint_reports_samples_and_slos():
    platform = ObservabilityPlatform()
    platform.record_execution("exec-1", success=True, duration_ms=100.0)
    response = build_client(platform).get("/api/v1/observability/slos")
    assert response.status_code == 200
    body = response.json()
    assert body["samples"] == 1
    assert len(body["slos"]) == 3
    success = [
        slo for slo in body["slos"] if slo["slo_key"] == "execution_success"
    ][0]
    assert success["sli"] == 1.0
    assert success["met"] is True


def test_alerts_endpoint_lists_firing_alerts():
    platform = ObservabilityPlatform()
    _record(platform, 19, 11)
    response = build_client(platform).get("/api/v1/observability/alerts")
    assert response.status_code == 200
    body = response.json()
    assert {a["rule_key"] for a in body["firing"]} == {"high_error_rate"}
    # One firing alert with no correlation id: one "platform" incident.
    assert len(body["incidents"]) == 1
    assert body["incidents"][0]["key"] == "platform"
    assert body["suppressions"] == {}


def test_suppress_endpoint_silences_a_rule():
    platform = ObservabilityPlatform()
    _record(platform, 0, 30)
    client = build_client(platform)
    response = client.post(
        "/api/v1/observability/alerts/high_error_rate/suppress",
        json={"minutes": 30},
    )
    assert response.status_code == 200
    assert response.json()["rule_key"] == "high_error_rate"
    assert build_client(platform).get(
        "/api/v1/observability/alerts"
    ).json()["firing"] == []


def test_suppress_endpoint_rejects_unknown_rule():
    response = build_client(ObservabilityPlatform()).post(
        "/api/v1/observability/alerts/nope/suppress",
        json={"minutes": 30},
    )
    assert response.status_code == 404


def test_acknowledge_endpoint_marks_the_alert():
    platform = ObservabilityPlatform()
    _record(platform, 0, 30)
    client = build_client(platform)
    firing = client.get("/api/v1/observability/alerts").json()["firing"]
    fingerprint = firing[0]["fingerprint"]
    response = client.post(
        "/api/v1/observability/alerts/high_error_rate/acknowledge",
        json={"fingerprint": fingerprint},
    )
    assert response.status_code == 200
    assert response.json()["fingerprint"] == fingerprint
    acknowledged = client.get(
        "/api/v1/observability/alerts"
    ).json()["firing"][0]
    assert acknowledged["acknowledged"] is True


def test_acknowledge_endpoint_rejects_unknown_fingerprint():
    response = build_client(ObservabilityPlatform()).post(
        "/api/v1/observability/alerts/high_error_rate/acknowledge",
        json={"fingerprint": "missing"},
    )
    assert response.status_code == 404


def test_dashboards_endpoint_lists_the_catalog():
    response = build_client(ObservabilityPlatform()).get(
        "/api/v1/observability/dashboards"
    )
    assert response.status_code == 200
    keys = {
        d["key"] for d in response.json()["dashboards"]
    }
    assert len(keys) == 10
    assert "executive" in keys
    assert "cost" in keys


def test_dashboard_endpoint_returns_one_dashboard():
    response = build_client(ObservabilityPlatform()).get(
        "/api/v1/observability/dashboards/executive"
    )
    assert response.status_code == 200
    assert response.json()["key"] == "executive"
    assert len(response.json()["panels"]) == 3


def test_dashboard_endpoint_returns_grafana_format():
    response = build_client(ObservabilityPlatform()).get(
        "/api/v1/observability/dashboards/api?format=grafana"
    )
    assert response.status_code == 200
    assert response.json()["title"] == "API Dashboard"
    assert response.json()["uid"] == "llm-api"


def test_dashboard_endpoint_rejects_unknown_key():
    response = build_client(ObservabilityPlatform()).get(
        "/api/v1/observability/dashboards/nope"
    )
    assert response.status_code == 404


def test_dashboard_endpoint_rejects_unknown_format():
    response = build_client(ObservabilityPlatform()).get(
        "/api/v1/observability/dashboards/api?format=csv"
    )
    assert response.status_code == 400


def test_cost_endpoint_reports_zero_by_default():
    response = build_client(ObservabilityPlatform()).get(
        "/api/v1/observability/cost"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_cost"] == 0.0
    assert body["over_budget"] is False


def test_read_scope_cannot_suppress_or_acknowledge():
    client = build_client(ObservabilityPlatform(), scope="read")
    assert client.post(
        "/api/v1/observability/alerts/high_error_rate/suppress",
        json={"minutes": 30},
    ).status_code == 403
    assert client.post(
        "/api/v1/observability/alerts/high_error_rate/acknowledge",
        json={"fingerprint": "x"},
    ).status_code == 403


def test_read_scope_can_read_reports():
    client = build_client(ObservabilityPlatform(), scope="read")
    assert client.get("/api/v1/observability/slos").status_code == 200
    assert client.get("/api/v1/observability/alerts").status_code == 200
    assert client.get(
        "/api/v1/observability/dashboards"
    ).status_code == 200
    assert client.get("/api/v1/observability/cost").status_code == 200
    assert client.get("/metrics").status_code == 200
