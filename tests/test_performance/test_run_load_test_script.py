"""Tests for the load-test CLI script (V1.32 #151)."""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, "scripts")

from run_load_test import main  # noqa: E402


def test_cli_gate_run_passes(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PERF_DATA_DIR", str(tmp_path))
    output = tmp_path / "run.json"
    code = main(
        [
            "--scenario",
            "gate",
            "--iterations",
            "5",
            "--output",
            str(output),
        ]
    )
    assert code == 0
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["metrics"]["requests"] == 5
    assert data["scenario"]["name"] == "gate"


def test_cli_gate_flag_fails_on_slow_target(tmp_path, monkeypatch) -> None:
    # A run whose p95 is over budget must exit 1 with --gate.
    # The noop target is fast, so force the budget down instead.
    monkeypatch.setenv("LLM_PERF_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_PERF_P95_LATENCY_MS", "0.000001")
    code = main(["--scenario", "gate", "--iterations", "3", "--gate"])
    assert code == 1


def test_cli_rejects_non_localhost_url(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PERF_DATA_DIR", str(tmp_path))
    code = main(["--scenario", "gate", "--url", "http://example.com/health"])
    assert code == 2


def test_cli_invalid_scenario(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PERF_DATA_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        main(["--scenario", "nope"])


def test_cli_promote_baseline(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("LLM_PERF_DATA_DIR", str(tmp_path))
    code = main(
        [
            "--scenario",
            "gate",
            "--iterations",
            "3",
            "--promote-baseline",
        ]
    )
    assert code == 0
    assert "baseline promoted" in capsys.readouterr().out
    assert (tmp_path / "baselines" / "gate.json").exists()


def test_cli_localhost_url_target(tmp_path, monkeypatch) -> None:
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("LLM_PERF_DATA_DIR", str(tmp_path))
    try:
        code = main(
            [
                "--scenario",
                "gate",
                "--iterations",
                "3",
                "--url",
                f"http://127.0.0.1:{port}/health",
            ]
        )
        assert code == 0
    finally:
        server.shutdown()
        os.environ.pop("LLM_PERF_DATA_DIR", None)
