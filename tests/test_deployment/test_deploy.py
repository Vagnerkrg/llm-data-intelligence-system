"""Tests for scripts/deploy.py (V1.32 CI fix).

Covers the /health wait: it returns as soon as the API answers 200,
gives up after the configured timeout, and the default timeout (300 s)
matches the container smoke test (scripts/smoke_test.py waits up to
5 minutes). Connection errors — a reset connection, a refused
connection, a timeout — are "not ready yet" and retried until the
deadline, never a crash on the first probe. No Docker is needed for
these tests.
"""

import inspect
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scripts.deploy import _wait_for_health, main

SHA = "a" * 40


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - stdlib handler name
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "healthy"}')
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):  # keep the test output quiet
        pass


@pytest.fixture()
def health_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_wait_for_health_returns_true_when_healthy(health_server):
    assert _wait_for_health(health_server, timeout_seconds=10) is True


def test_wait_for_health_times_out_when_nothing_listens():
    # Port 1 never answers on localhost; the wait must give up fast.
    assert _wait_for_health("http://127.0.0.1:1", timeout_seconds=1) is False


def test_wait_for_health_retries_after_connection_reset(
    health_server, monkeypatch
):
    """A reset connection is "not ready yet", not a crash (CI run 47597289141).

    The Deploy development job failed because the first probe hit the
    container while the app was still starting and urlopen raised
    ConnectionResetError unwrapped; the old except clause only caught
    URLError/TimeoutError, so the exception killed the deploy.
    """
    real_urlopen = urllib.request.urlopen
    attempts = {"count": 0}

    def _flaky(*args, **kwargs):
        attempts["count"] += 1
        if attempts["count"] <= 2:
            raise ConnectionResetError(104, "Connection reset by peer")
        return real_urlopen(*args, **kwargs)

    monkeypatch.setattr(urllib.request, "urlopen", _flaky)
    assert _wait_for_health(health_server, timeout_seconds=10) is True
    assert attempts["count"] == 3


def test_wait_for_health_retries_after_connection_refused(
    health_server, monkeypatch
):
    """A refused connection is retried the same way, until the app listens."""
    real_urlopen = urllib.request.urlopen
    attempts = {"count": 0}

    def _flaky(*args, **kwargs):
        attempts["count"] += 1
        if attempts["count"] <= 2:
            raise ConnectionRefusedError(111, "Connection refused")
        return real_urlopen(*args, **kwargs)

    monkeypatch.setattr(urllib.request, "urlopen", _flaky)
    assert _wait_for_health(health_server, timeout_seconds=10) is True
    assert attempts["count"] == 3


def test_wait_for_health_gives_up_after_repeated_resets(monkeypatch, capsys):
    """Resets forever: give up after the timeout, with a clear message."""

    def _always_reset(*args, **kwargs):
        raise ConnectionResetError(104, "Connection reset by peer")

    monkeypatch.setattr(urllib.request, "urlopen", _always_reset)
    assert (
        _wait_for_health("http://127.0.0.1:8000", timeout_seconds=1) is False
    )
    out = capsys.readouterr().out
    assert "last error" in out
    assert "Connection reset by peer" in out


def test_default_health_timeout_is_300_seconds():
    assert (
        inspect.signature(_wait_for_health)
        .parameters["timeout_seconds"]
        .default
        == 300
    )


def test_main_accepts_health_timeout_flag(monkeypatch):
    """--health-timeout parses and a dry run exits 0 without Docker."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert (
        main(
            [
                "--environment",
                "development",
                "--image",
                f"llm-data-intelligence-system:{SHA}",
                "--commit-sha",
                SHA,
                "--health-timeout",
                "5",
                "--dry-run",
            ]
        )
        == 0
    )
