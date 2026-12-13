"""Tests for bench/clean-PC validation gate (issue #211)."""

import pytest

from src.onpremise.validation import (
    REQUIRED_CHECKS,
    ValidationRun,
    validation_gate,
)


def _passed_run(environment, version="1.0.0"):
    run = ValidationRun(environment=environment, package_version=version)
    for check in REQUIRED_CHECKS[environment]:
        run.record(check, "passed", evidence=f"{check} observed ok")
    return run


def test_bench_requires_boot_auto_start():
    assert "boot_auto_start" in REQUIRED_CHECKS["bench_lab_server"]
    assert "boot_auto_start" not in REQUIRED_CHECKS["clean_pc"]


def test_clean_pc_requires_clone_and_run_as_user():
    assert "clone_and_run_as_user" in REQUIRED_CHECKS["clean_pc"]


def test_unknown_environment_rejected():
    with pytest.raises(ValueError):
        ValidationRun(environment="cloud", package_version="1.0.0")


def test_unknown_check_for_environment_rejected():
    run = ValidationRun(environment="clean_pc", package_version="1.0.0")
    with pytest.raises(ValueError):
        run.record("boot_auto_start", "passed", evidence="ok")


def test_passing_requires_evidence():
    run = ValidationRun(environment="bench_lab_server", package_version="1.0.0")
    with pytest.raises(ValueError):
        run.record("health_ok", "passed")


def test_evidence_must_not_carry_access_details():
    run = ValidationRun(environment="bench_lab_server", package_version="1.0.0")
    with pytest.raises(ValueError):
        run.record("health_ok", "passed", evidence="ok at 10.0.0.1")


def test_incomplete_run_does_not_pass():
    run = ValidationRun(environment="clean_pc", package_version="1.0.0")
    run.record("health_ok", "passed", evidence="health observed ok")
    assert not run.passed
    assert "package_installs" in run.missing_checks


def test_failed_check_blocks_and_is_reported():
    run = _passed_run("bench_lab_server")
    run.record("health_ok", "failed")
    assert not run.passed
    assert run.failed_checks == ("health_ok",)


def test_gate_requires_both_environments():
    gate = validation_gate((_passed_run("bench_lab_server"),))
    assert not gate["ready"]
    assert gate["missing_environments"] == ("clean_pc",)


def test_gate_requires_same_version():
    gate = validation_gate(
        (_passed_run("bench_lab_server", "1.0.0"), _passed_run("clean_pc", "1.1.0"))
    )
    assert not gate["ready"]
    assert not gate["same_version"]


def test_gate_ready_when_both_pass_same_version():
    gate = validation_gate(
        (_passed_run("bench_lab_server"), _passed_run("clean_pc"))
    )
    assert gate["ready"]
    assert gate["environments"]["clean_pc"]["passed"]
