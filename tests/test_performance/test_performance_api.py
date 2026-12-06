"""Tests for the performance API routes (V1.32 #151).

The app's dependency overrides are saved and restored around each
test so other test modules (which set their own overrides at import
time) are not disturbed.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.auth import ApiKey, verify_api_key
from src.api.dependencies import get_performance_platform
from src.performance.config import load_performance_config
from src.performance.platform import PerformancePlatform
from tests.test_performance.conftest import make_run


@pytest.fixture()
def platform(tmp_path):
    return PerformancePlatform(
        load_performance_config({"LLM_PERF_DATA_DIR": str(tmp_path)})
    )


@pytest.fixture()
def client(platform):
    saved = dict(app.dependency_overrides)
    execute = ApiKey(key_id="tests", scope="execute")
    read_only = ApiKey(key_id="tests-ro", scope="read")
    app.dependency_overrides[verify_api_key] = lambda: execute
    app.dependency_overrides[get_performance_platform] = lambda: platform
    try:
        yield TestClient(app), platform, read_only
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_health_endpoint(client) -> None:
    http, _, _ = client
    response = http.get("/api/v1/performance/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["runs_recorded"] == 0


def test_scenarios_endpoint(client) -> None:
    http, _, _ = client
    response = http.get("/api/v1/performance/scenarios")
    assert response.status_code == 200
    body = response.json()
    assert "gate" in [item["name"] for item in body["presets"]]
    assert "load" in body["kinds"]
    assert "daily" in body["report_names"]


def test_dashboard_empty(client) -> None:
    http, _, _ = client
    response = http.get("/api/v1/performance/dashboard")
    assert response.status_code == 200
    assert response.json()["runs_considered"] == 0


def test_run_scenario_via_api(client) -> None:
    http, platform, _ = client
    response = http.post(
        "/api/v1/performance/runs",
        json={"scenario": "gate", "max_iterations": 5},
    )
    assert response.status_code == 202
    body = response.json()
    assert body["metrics"]["requests"] == 5
    assert body["gate_verdict"] == "PASS"
    assert platform.health()["runs_recorded"] == 1


def test_run_scenario_unknown_preset(client) -> None:
    http, _, _ = client
    response = http.post("/api/v1/performance/runs", json={"scenario": "nope"})
    assert response.status_code == 400


def test_run_scenario_non_noop_target_rejected(client) -> None:
    http, _, _ = client
    response = http.post(
        "/api/v1/performance/runs",
        json={"scenario": "gate", "target": "http://example.com"},
    )
    assert response.status_code == 400


def test_get_run_and_reports(client) -> None:
    http, platform, _ = client
    run = make_run()
    platform.record_external_run(run)
    response = http.get(f"/api/v1/performance/runs/{run.run_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["run"]["run_id"] == run.run_id
    assert body["gate"]["verdict"] == "PASS"
    assert body["baseline_comparison"] is None
    assert body["bottlenecks"] == []

    response = http.get("/api/v1/performance/runs/missing")
    assert response.status_code == 404

    response = http.get("/api/v1/performance/reports/daily")
    assert response.status_code == 200
    assert response.json()["insufficient_data"] is True

    response = http.get("/api/v1/performance/reports/nope")
    assert response.status_code == 400


def test_promote_baseline_via_api(client) -> None:
    http, platform, _ = client
    response = http.post("/api/v1/performance/baselines/normal")
    assert response.status_code == 404
    platform.record_external_run(make_run())
    response = http.post("/api/v1/performance/baselines/normal")
    assert response.status_code == 200
    assert response.json()["baseline"]["scenario_name"] == "normal"
    response = http.get("/api/v1/performance/baselines")
    assert len(response.json()["baselines"]) == 1


def test_alerts_suppress_and_acknowledge(client) -> None:
    http, platform, _ = client
    slow = make_run(durations=(3000.0, 3000.0, 3000.0), run_id="run-0001")
    platform.record_external_run(slow)
    response = http.get("/api/v1/performance/alerts")
    assert response.status_code == 200
    fired = response.json()["fired"]
    assert len(fired) >= 1
    fingerprint = fired[0]["fingerprint"]
    response = http.post(f"/api/v1/performance/alerts/{fingerprint}/acknowledge")
    assert response.status_code == 200
    response = http.post("/api/v1/performance/alerts/latency/suppress")
    assert response.status_code == 200
    response = http.post("/api/v1/performance/alerts/nope/suppress")
    assert response.status_code == 404


def test_optimization_and_correlate_endpoints(client) -> None:
    http, platform, _ = client
    platform.record_external_run(
        make_run(durations=(100.0, 100.0, 100.0), run_id="run-0001")
    )
    platform.record_external_run(
        make_run(durations=(80.0, 80.0, 80.0), run_id="run-0002")
    )
    response = http.post(
        "/api/v1/performance/optimizations/evaluate",
        json={"before_run_id": "run-0001", "after_run_id": "run-0002"},
    )
    assert response.status_code == 200
    assert response.json()["evaluation"]["decision"] == "Improve"

    response = http.post(
        "/api/v1/performance/runs/run-0001/correlate",
        json={
            "max_rps": 100.0,
            "max_concurrent": 50,
            "cpu_cores": 4,
            "memory_gb": 8.0,
        },
    )
    assert response.status_code == 200
    assert response.json()["correlation"]["behaviour"] == "under-utilized"

    response = http.post(
        "/api/v1/performance/optimizations/evaluate",
        json={"before_run_id": "run-0001", "after_run_id": "missing"},
    )
    assert response.status_code == 404


def test_read_only_key_cannot_run_scenario(client) -> None:
    http, platform, read_only = client
    app.dependency_overrides[verify_api_key] = lambda: read_only
    response = http.post(
        "/api/v1/performance/runs",
        json={"scenario": "gate", "max_iterations": 2},
    )
    assert response.status_code == 403
    # Reads still work with the read-only key.
    response = http.get("/api/v1/performance/health")
    assert response.status_code == 200
