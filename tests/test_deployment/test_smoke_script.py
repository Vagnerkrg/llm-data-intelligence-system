"""Unit tests for scripts/smoke_test.py — the readiness wait.

The CI smoke step runs right after `docker run`, so the app may still
be starting (loading the embedding model) when the first request hits.
These tests cover the retry added for that: `_request` must not crash
on a reset connection, and `wait_for_health` must poll until the app
is ready instead of failing on the first attempt.
"""

import importlib.util
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"


@pytest.fixture()
def smoke():
    """Load scripts/smoke_test.py by path (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location(
        "smoke_test_under_test", SCRIPTS_DIR / "smoke_test.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_request_returns_zero_on_connection_reset(smoke, monkeypatch):
    """A reset connection is a failed check, not a crash (CI run #11)."""

    def _raise_reset(*args, **kwargs):
        raise ConnectionResetError(104, "Connection reset by peer")

    monkeypatch.setattr("urllib.request.urlopen", _raise_reset)
    status, body = smoke._request("GET", "http://localhost:8000/health")
    assert status == 0
    assert "connection failed" in body["error"]


def test_wait_for_health_returns_true_when_healthy(smoke, monkeypatch):
    calls = []

    def _healthy(method, url, api_key=None, payload=None):
        calls.append(url)
        return 200, {"status": "healthy"}

    monkeypatch.setattr(smoke, "_request", _healthy)
    assert smoke.wait_for_health("http://localhost:8000") is True
    assert len(calls) == 1


def test_wait_for_health_retries_until_ready(smoke, monkeypatch):
    attempts = {"count": 0}

    def _flaky(method, url, api_key=None, payload=None):
        attempts["count"] += 1
        if attempts["count"] < 3:
            return 0, {"error": "connection failed"}
        return 200, {"status": "healthy"}

    monkeypatch.setattr(smoke, "_request", _flaky)
    monkeypatch.setattr(smoke, "HEALTH_INTERVAL_S", 0)
    assert smoke.wait_for_health("http://localhost:8000") is True
    assert attempts["count"] == 3


def test_wait_for_health_gives_up_after_all_attempts(smoke, monkeypatch):
    monkeypatch.setattr(smoke, "_request", lambda *a, **k: (0, {}))
    monkeypatch.setattr(smoke, "HEALTH_ATTEMPTS", 3)
    monkeypatch.setattr(smoke, "HEALTH_INTERVAL_S", 0)
    assert smoke.wait_for_health("http://localhost:8000") is False


def test_run_smoke_tests_fails_fast_when_app_never_ready(
    smoke, monkeypatch, capsys
):
    monkeypatch.setattr(smoke, "_request", lambda *a, **k: (0, {}))
    monkeypatch.setattr(smoke, "HEALTH_ATTEMPTS", 2)
    monkeypatch.setattr(smoke, "HEALTH_INTERVAL_S", 0)
    passed, failed = smoke.run_smoke_tests("http://localhost:8000", None, None)
    assert (passed, failed) == (0, 1)
    assert "did not become ready in time" in capsys.readouterr().out
