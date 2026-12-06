"""Tests for dependency health checks and readiness (issue #159)."""

import pytest

from src.observability.services.health import (
    HealthChecker,
    default_health_checker,
    process_resources_check,
    storage_check,
)


def test_process_resources_check_reports_usage():
    ok, detail = process_resources_check()
    assert isinstance(ok, bool)
    assert "cpu=" in detail
    assert "memory=" in detail
    assert "disk=" in detail


def test_storage_check_accepts_writable_directory(tmp_path):
    ok, detail = storage_check(str(tmp_path))
    assert ok is True
    assert str(tmp_path) in detail


def test_storage_check_rejects_missing_directory():
    ok, detail = storage_check("/nonexistent-dir-llm-observability")
    assert ok is False
    assert "not writable" in detail


def test_checker_runs_registered_checks():
    checker = HealthChecker()
    checker.register("database", lambda: (True, "ok"))
    checker.register("queue", lambda: (False, "connection refused"))
    statuses = checker.check_all()
    assert [status.name for status in statuses] == ["database", "queue"]
    assert statuses[0].ok is True
    assert statuses[1].ok is False
    assert statuses[1].detail == "connection refused"


def test_checker_rejects_empty_name():
    checker = HealthChecker()
    with pytest.raises(ValueError):
        checker.register("", lambda: (True, "ok"))


def test_checker_raises_for_unknown_dependency():
    checker = HealthChecker()
    with pytest.raises(ValueError):
        checker.check("missing")


def test_readiness_is_ready_when_all_checks_pass():
    checker = HealthChecker()
    checker.register("a", lambda: (True, "ok"))
    checker.register("b", lambda: (True, "ok"))
    report = checker.readiness()
    assert report["status"] == "ready"
    assert len(report["dependencies"]) == 2


def test_readiness_is_degraded_when_any_check_fails():
    checker = HealthChecker()
    checker.register("a", lambda: (True, "ok"))
    checker.register("b", lambda: (False, "down"))
    report = checker.readiness()
    assert report["status"] == "degraded"
    assert report["dependencies"][1]["ok"] is False


def test_dependency_map_for_alerting():
    checker = HealthChecker()
    checker.register("database", lambda: (True, "ok"))
    checker.register("cache", lambda: (False, "down"))
    assert checker.dependency_map() == {"database": True, "cache": False}


def test_default_checker_has_process_and_storage():
    checker = default_health_checker()
    names = {status.name for status in checker.check_all()}
    assert names == {"process", "storage"}
