"""Tests for the load harness (V1.32 #151)."""

from __future__ import annotations

import pytest

from src.performance.harness import LoadRunner, TargetResult, http_target, noop_target
from src.performance.scenarios import Scenario


def _scenario(**overrides: object) -> Scenario:
    base = {
        "name": "test",
        "kind": "load",
        "virtual_users": 2,
        "duration_seconds": 1,
    }
    base.update(overrides)
    return Scenario(**base)  # type: ignore[arg-type]


def test_noop_target_is_ok() -> None:
    assert noop_target().status == "ok"


def test_runner_counts_iterations_deterministically() -> None:
    runner = LoadRunner()
    scenario = _scenario(max_iterations=10)
    run = runner.run(scenario, noop_target, target_name="noop")
    assert run.metrics.requests == 10
    assert run.metrics.errors == 0
    assert run.metrics.error_rate == 0.0
    assert run.metrics.throughput_rps > 0
    assert run.metrics.latency.count == 10
    assert run.target == "noop"


def test_runner_records_target_errors() -> None:
    def failing() -> TargetResult:
        raise RuntimeError("kaboom")

    runner = LoadRunner()
    run = runner.run(_scenario(max_iterations=6), failing)
    assert run.metrics.requests == 6
    assert run.metrics.errors == 6
    assert run.metrics.error_rate == 1.0
    assert run.metrics.latency.count == 0
    assert "RuntimeError" in (run.samples[0].error or "")


def test_runner_records_error_results() -> None:
    runner = LoadRunner()
    run = runner.run(
        _scenario(max_iterations=4),
        lambda: TargetResult(status="error", error="HTTP 500"),
    )
    assert run.metrics.errors == 4
    assert run.samples[0].error == "HTTP 500"


def test_runner_records_stage_durations() -> None:
    def staged() -> TargetResult:
        return TargetResult(
            status="ok",
            stage_durations_ms={"database": 12.0, "provider": 8.0},
        )

    runner = LoadRunner()
    run = runner.run(_scenario(max_iterations=4), staged)
    assert set(run.metrics.stages) == {"database", "provider"}
    assert run.metrics.stages["database"].mean_ms == pytest.approx(12.0)


def test_runner_run_ids_are_unique() -> None:
    runner = LoadRunner()
    first = runner.run(_scenario(max_iterations=1), noop_target)
    second = runner.run(_scenario(max_iterations=1), noop_target)
    assert first.run_id != second.run_id


def test_run_serialization_round_trip() -> None:
    from src.performance.harness import LoadRun

    runner = LoadRunner()
    run = runner.run(_scenario(max_iterations=3), noop_target)
    rebuilt = LoadRun.from_full_dict(run.to_full_dict())
    assert rebuilt.run_id == run.run_id
    assert rebuilt.metrics.requests == run.metrics.requests
    assert rebuilt.metrics.latency.p95_ms == run.metrics.latency.p95_ms
    assert len(rebuilt.samples) == 3


def test_http_target_local_server() -> None:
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
    try:
        runner = LoadRunner()
        run = runner.run(
            _scenario(max_iterations=3),
            http_target(f"http://127.0.0.1:{port}/health"),
            target_name="http",
        )
        assert run.metrics.requests == 3
        assert run.metrics.errors == 0
    finally:
        server.shutdown()


def test_http_target_connection_refused_is_error() -> None:
    runner = LoadRunner()
    run = runner.run(
        _scenario(max_iterations=2),
        http_target("http://127.0.0.1:1/nope", timeout_seconds=1.0),
    )
    assert run.metrics.errors == 2
    assert run.metrics.error_rate == 1.0
