"""Capacity API tests (V1.32 #150), isolated app like other API tests."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.auth import ApiKey, require_execute_scope, verify_api_key
from src.api.dependencies import get_capacity_platform
from src.api.error_handlers import api_exception_handler
from src.api.exceptions import APIException
from src.api.routes_capacity import router
from src.capacity.config import CapacityConfig
from src.capacity.platform import CapacityPlatform


def build_client(tmp_path) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.add_exception_handler(APIException, api_exception_handler)
    platform = CapacityPlatform(
        CapacityConfig(
            data_dir=str(tmp_path),
            current_instances=2,
            requests_per_minute_per_instance=100.0,
        )
    )
    app.dependency_overrides[get_capacity_platform] = lambda: platform
    app.dependency_overrides[verify_api_key] = lambda: ApiKey(scope="execute")
    app.dependency_overrides[require_execute_scope] = lambda: ApiKey(
        scope="execute"
    )
    return TestClient(app)


def test_dashboard_insufficient_data_then_ok(tmp_path):
    client = build_client(tmp_path)
    assert client.get("/api/v1/capacity/dashboard").json()["status"] == (
        "insufficient_data"
    )
    response = client.post(
        "/api/v1/capacity/samples",
        json={"cpu_percent": 90, "requests_per_minute": 180},
    )
    assert response.status_code == 200
    dashboard = client.get("/api/v1/capacity/dashboard").json()
    assert dashboard["status"] == "ok"
    assert dashboard["samples"] == 1


def test_analyze_returns_decision(tmp_path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/v1/capacity/analyze",
        json={"sample": {"cpu_percent": 95, "requests_per_minute": 190}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["decision"]["action"] == "scale_out"
    assert body["alerts"]


def test_unknown_report_is_404(tmp_path):
    client = build_client(tmp_path)
    assert client.get("/api/v1/capacity/reports/nope").status_code == 404


def test_invalid_sample_is_rejected(tmp_path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/v1/capacity/samples", json={"cpu_percent": 500}
    )
    assert response.status_code == 422
