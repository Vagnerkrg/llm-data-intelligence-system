"""Tests for scripts/deploy.py (V1.32 CI fix).

Covers the /health wait: it returns as soon as the API answers 200,
gives up after the configured timeout, and the default timeout (300 s)
matches the container smoke test (scripts/smoke_test.py waits up to
5 minutes). Connection errors — a reset connection, a refused
connection, a timeout — are "not ready yet" and retried until the
deadline, never a crash on the first probe. No Docker is needed for
these tests.

Also covers the ephemeral staging key: staging without LLM_API_KEY
mints a one-run key so the strict gate passes, the key is also
written to the Compose ``.env`` (the container reads ``.env``, not
this process), production without a key still fails closed and
touches no file, and the generated key never appears in the output.
Both strict environments (staging and production) also force
``DEBUG=false`` in the Compose ``.env`` before ``docker compose up``.
"""

import inspect
import os
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from scripts.deploy import (
    _record_debug_false_in_env_file,
    _record_ephemeral_key_in_env_file,
    _wait_for_health,
    main,
)

SHA = "a" * 40

# Fixed stand-in for the random ephemeral key, so the tests can prove
# the generated value is used (set in the environment) but never printed.
EPHEMERAL_KEY = "ephemeral-test-key-for-staging-only"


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


def _staging_dry_run_args():
    return [
        "--environment",
        "staging",
        "--image",
        f"llm-data-intelligence-system:{SHA}",
        "--commit-sha",
        SHA,
        "--dry-run",
    ]


def test_main_staging_without_key_generates_ephemeral_key(monkeypatch):
    """Staging without LLM_API_KEY mints a one-run key and passes the gate.

    CI staging is ephemeral (the runner is torn down afterwards) and
    no real key is stored in GitHub, so the deploy generates a random
    key for this run only — the strict gate, which requires a real key
    in staging, is satisfied. The key lands in the process environment
    and in the env passed to the gate.
    """
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("secrets.token_urlsafe", lambda n: EPHEMERAL_KEY)
    try:
        assert main(_staging_dry_run_args()) == 0
        assert os.environ.get("LLM_API_KEY") == EPHEMERAL_KEY
    finally:
        os.environ.pop("LLM_API_KEY", None)


def test_main_staging_with_real_key_keeps_it(monkeypatch):
    """A configured LLM_API_KEY is used as-is; nothing is generated."""
    monkeypatch.setenv("LLM_API_KEY", "real-key-from-ci-secrets")
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert main(_staging_dry_run_args()) == 0
    assert os.environ["LLM_API_KEY"] == "real-key-from-ci-secrets"


def test_main_production_without_key_still_fails(monkeypatch):
    """Production without a real key still fails closed (no key minted)."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert (
        main(
            [
                "--environment",
                "production",
                "--image",
                f"llm-data-intelligence-system:{SHA}",
                "--commit-sha",
                SHA,
                "--confirm-production",
                "--dry-run",
            ]
        )
        == 1
    )
    assert "LLM_API_KEY" not in os.environ


def test_ephemeral_staging_key_never_printed(monkeypatch, capfd):
    """The generated key must never appear in the deploy output.

    ``capfd`` (not ``capsys``) is used on purpose: the config gate
    runs as a subprocess, and only fd-level capture sees its output.
    """
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("secrets.token_urlsafe", lambda n: EPHEMERAL_KEY)
    try:
        assert main(_staging_dry_run_args()) == 0
    finally:
        os.environ.pop("LLM_API_KEY", None)
    captured = capfd.readouterr()
    assert EPHEMERAL_KEY not in captured.out
    assert EPHEMERAL_KEY not in captured.err


def _patch_deploy_stubs(monkeypatch):
    """Let a non-dry-run ``main()`` finish without Docker or a live API."""
    monkeypatch.setattr("scripts.deploy._run", lambda *a, **k: 0)
    monkeypatch.setattr(
        "scripts.deploy._wait_for_health", lambda *a, **k: True
    )
    monkeypatch.setattr(
        "scripts.deploy.collect_snapshot", lambda *a, **k: object()
    )
    monkeypatch.setattr(
        "scripts.deploy.validate_post_deploy",
        lambda *a, **k: SimpleNamespace(passed=True, checks=[]),
    )


def test_main_staging_without_key_writes_ephemeral_key_to_env(
    tmp_path, monkeypatch, capfd
):
    """Staging: the ephemeral key also lands in the Compose ``.env``.

    The api container reads ``.env`` (docker-compose ``env_file``),
    not this process, and its entrypoint re-runs the strict gate —
    the minted key must be written there before ``docker compose
    up``, or the container rejects the placeholder
    ``ci_write_env.py`` left and the health wait times out. Only
    the ``LLM_API_KEY`` line changes; the rest is preserved, and
    the key never appears in the output.
    """
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=LLM Data Intelligence System\n"
        "LLM_API_KEY=<redacted>\n"
        "LLM_API_KEY_READONLY=your_readonly_key_here\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("scripts.deploy.ENV_FILE", env_file)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("secrets.token_urlsafe", lambda n: EPHEMERAL_KEY)
    _patch_deploy_stubs(monkeypatch)
    try:
        assert (
            main(
                [
                    "--environment",
                    "staging",
                    "--image",
                    f"llm-data-intelligence-system:{SHA}",
                    "--commit-sha",
                    SHA,
                ]
            )
            == 0
        )
    finally:
        os.environ.pop("LLM_API_KEY", None)
    content = env_file.read_text(encoding="utf-8")
    assert f"LLM_API_KEY={EPHEMERAL_KEY}" in content
    assert "your_api_key_here" not in content
    assert "LLM_API_KEY_READONLY=your_readonly_key_here" in content
    captured = capfd.readouterr()
    assert EPHEMERAL_KEY not in captured.out
    assert EPHEMERAL_KEY not in captured.err


def test_main_production_without_key_writes_nothing_to_env(
    tmp_path, monkeypatch
):
    """Production without a real key fails closed and touches no file."""
    env_file = tmp_path / ".env"
    original = "LLM_API_KEY=<redacted>\n"
    env_file.write_text(original, encoding="utf-8")
    monkeypatch.setattr("scripts.deploy.ENV_FILE", env_file)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert (
        main(
            [
                "--environment",
                "production",
                "--image",
                f"llm-data-intelligence-system:{SHA}",
                "--commit-sha",
                SHA,
                "--confirm-production",
                "--dry-run",
            ]
        )
        == 1
    )
    assert env_file.read_text(encoding="utf-8") == original
    assert "LLM_API_KEY" not in os.environ


def test_record_ephemeral_key_appends_missing_line(tmp_path, monkeypatch):
    """No LLM_API_KEY line yet: the helper appends one at the end."""
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=x\n", encoding="utf-8")
    monkeypatch.setattr("scripts.deploy.ENV_FILE", env_file)
    assert _record_ephemeral_key_in_env_file(EPHEMERAL_KEY) is True
    assert env_file.read_text(encoding="utf-8") == (
        f"APP_NAME=x\nLLM_API_KEY={EPHEMERAL_KEY}\n"
    )


def test_record_ephemeral_key_missing_file_returns_false(
    tmp_path, monkeypatch
):
    """No `.env` at all: report False and create nothing."""
    monkeypatch.setattr("scripts.deploy.ENV_FILE", tmp_path / ".env")
    assert _record_ephemeral_key_in_env_file(EPHEMERAL_KEY) is False
    assert not (tmp_path / ".env").exists()


def test_main_staging_forces_debug_false_in_env(tmp_path, monkeypatch):
    """Staging: DEBUG=true in the Compose `.env` becomes false.

    The container reads `.env`, not this process, and staging is a
    strict environment whose gate rejects DEBUG=true — the value
    ci_write_env.py copies from `.env.example`. The deploy must
    rewrite that line before `docker compose up`, preserving every
    other line. Runs with a real key set, proving the DEBUG fix is
    independent of the ephemeral-key path.
    """
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=LLM Data Intelligence System\n"
        "DEBUG=true\n"
        "LLM_API_KEY=<redacted>\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("scripts.deploy.ENV_FILE", env_file)
    monkeypatch.setenv("LLM_API_KEY", "a-real-staging-key-for-tests")
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _patch_deploy_stubs(monkeypatch)
    try:
        assert (
            main(
                [
                    "--environment",
                    "staging",
                    "--image",
                    f"llm-data-intelligence-system:{SHA}",
                    "--commit-sha",
                    SHA,
                ]
            )
            == 0
        )
    finally:
        os.environ.pop("LLM_API_KEY", None)
    content = env_file.read_text(encoding="utf-8")
    assert "DEBUG=false" in content
    assert "DEBUG=true" not in content
    assert "APP_NAME=LLM Data Intelligence System" in content



def test_main_production_forces_debug_false_in_env(tmp_path, monkeypatch):
    """Production: DEBUG=true in the Compose `.env` becomes false.

    Production is a strict environment like staging: the
    container's gate rejects DEBUG=true, which ci_write_env.py
    copies from `.env.example`. With real keys set, the deploy
    must rewrite that line before `docker compose up`,
    preserving every other line — otherwise the container exits
    before serving and the health wait times out.
    """
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=LLM Data Intelligence System\n"
        "DEBUG=true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("scripts.deploy.ENV_FILE", env_file)
    monkeypatch.setenv("LLM_API_KEY", "a-real-production-key-for-tests")
    monkeypatch.setenv("GROQ_API_KEY", "a-real-groq-key-for-tests")
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    _patch_deploy_stubs(monkeypatch)
    try:
        assert (
            main(
                [
                    "--environment",
                    "production",
                    "--image",
                    f"llm-data-intelligence-system:{SHA}",
                    "--commit-sha",
                    SHA,
                    "--confirm-production",
                ]
            )
            == 0
        )
    finally:
        os.environ.pop("LLM_API_KEY", None)
        os.environ.pop("GROQ_API_KEY", None)
    content = env_file.read_text(encoding="utf-8")
    assert "DEBUG=false" in content
    assert "DEBUG=true" not in content
    assert "APP_NAME=LLM Data Intelligence System" in content

def test_record_debug_false_appends_missing_line(tmp_path, monkeypatch):
    """No DEBUG line yet: the helper appends DEBUG=false at the end."""
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=x\n", encoding="utf-8")
    monkeypatch.setattr("scripts.deploy.ENV_FILE", env_file)
    assert _record_debug_false_in_env_file() is True
    assert env_file.read_text(encoding="utf-8") == (
        "APP_NAME=x\nDEBUG=false\n"
    )


def test_record_debug_false_missing_file_returns_false(
    tmp_path, monkeypatch
):
    """No `.env` at all: report False and create nothing."""
    monkeypatch.setattr("scripts.deploy.ENV_FILE", tmp_path / ".env")
    assert _record_debug_false_in_env_file() is False
    assert not (tmp_path / ".env").exists()
