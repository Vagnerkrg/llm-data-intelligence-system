"""Tests for the async API routes (V1.32 #158).

The app's dependency overrides are saved and restored around each
test so other test modules (which set their own overrides at import
time) are not disturbed.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.auth import ApiKey, verify_api_key
from src.api.dependencies import get_async_platform
from src.queue.platform import AsyncProcessingPlatform


@pytest.fixture()
def platform():
    return AsyncProcessingPlatform.from_configs()


@pytest.fixture()
def client(platform):
    saved = dict(app.dependency_overrides)
    execute = ApiKey(key_id="tests", scope="execute")
    read_only = ApiKey(key_id="tests-ro", scope="read")
    app.dependency_overrides[verify_api_key] = lambda: execute
    app.dependency_overrides[get_async_platform] = lambda: platform
    try:
        yield TestClient(app), platform, read_only
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_health_endpoint(client) -> None:
    http, platform, _ = client
    response = http.get("/api/v1/async/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["cache_backend"] == "memory"
    assert body["queue_backend"] == "memory"


def test_enqueue_and_get_job(client) -> None:
    http, platform, _ = client
    response = http.post(
        "/api/v1/async/jobs",
        json={"name": "noop", "payload": {}, "queue": "default"},
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert job_id
    got = http.get(f"/api/v1/async/jobs/{job_id}")
    assert got.status_code == 200
    assert got.json()["name"] == "noop"
    assert got.json()["status"] == "pending"


def test_enqueue_unknown_job_returns_400(client) -> None:
    http, _, _ = client
    response = http.post(
        "/api/v1/async/jobs", json={"name": "mystery", "payload": {}}
    )
    assert response.status_code == 400


def test_get_missing_job_returns_404(client) -> None:
    http, _, _ = client
    assert http.get("/api/v1/async/jobs/nope").status_code == 404


def test_queue_dashboard_and_reports(client) -> None:
    http, platform, _ = client
    platform.enqueue("noop", {})
    queues = http.get("/api/v1/async/queue")
    assert queues.status_code == 200
    assert queues.json()["queues"]["default"]["pending"] == 1
    dashboard = http.get("/api/v1/async/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["queue_depth"] == 1
    for name in ("queue-health", "cache", "dlq", "cost"):
        assert http.get(f"/api/v1/async/reports/{name}").status_code == 200
    assert http.get("/api/v1/async/reports/nope").status_code == 404


def test_cache_invalidate_endpoint(client) -> None:
    http, platform, _ = client
    platform.cache.set("a:1", 1)
    response = http.post(
        "/api/v1/async/cache/invalidate", json={"prefix": "a:"}
    )
    assert response.status_code == 200
    assert response.json()["removed"] == 1
    assert http.get("/api/v1/async/cache/stats").status_code == 200


def test_alerts_endpoint(client) -> None:
    http, _, _ = client
    response = http.get("/api/v1/async/alerts")
    assert response.status_code == 200
    assert response.json()["alerts"] == []
    assert response.json()["active"] == []


def test_requeue_endpoint(client) -> None:
    http, platform, _ = client
    job_id = platform.enqueue("noop", {}, max_retries=0)
    job = platform.queue_backend.dequeue("default", lease_seconds=30)
    assert job is not None
    platform.queue_backend.fail(job.job_id, "boom")
    response = http.post(f"/api/v1/async/jobs/{job_id}/requeue")
    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    assert platform.queue_backend.get(job_id).status.value == "pending"


def test_requeue_non_dead_job_returns_400(client) -> None:
    http, platform, _ = client
    job_id = platform.enqueue("noop", {})
    response = http.post(f"/api/v1/async/jobs/{job_id}/requeue")
    assert response.status_code == 400


def test_read_only_key_cannot_enqueue(client) -> None:
    http, platform, read_only = client
    app.dependency_overrides[verify_api_key] = lambda: read_only
    response = http.post(
        "/api/v1/async/jobs", json={"name": "noop", "payload": {}}
    )
    assert response.status_code == 403
    # ... but it can read the dashboard
    assert http.get("/api/v1/async/dashboard").status_code == 200
