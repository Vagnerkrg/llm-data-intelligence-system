"""Tests for installed-version updates / local migration (issue #210)."""

import pytest

from src.onpremise.updates import MigrationStep, UpdatePlan, parse_version, plan_update

STEPS = (
    MigrationStep("add_usage_table", "1.5.0", "1.6.0"),
    MigrationStep("index_documents", "1.6.0", "1.7.0"),
)


def test_parse_version():
    assert parse_version("1.5.0") == (1, 5, 0)
    with pytest.raises(ValueError):
        parse_version("v1.5")


def test_target_must_be_newer():
    with pytest.raises(ValueError, match="target_must_be_newer"):
        UpdatePlan("1.7.0", "1.6.0")


def test_migration_must_advance():
    with pytest.raises(ValueError):
        MigrationStep("bad", "1.6.0", "1.6.0")


def test_plan_selects_ordered_chain():
    plan = plan_update("1.5.0", "1.7.0", STEPS)
    assert [s.name for s in plan.steps] == ["add_usage_table", "index_documents"]


def test_no_migration_path_rejected():
    with pytest.raises(ValueError, match="no_migration_path"):
        plan_update("1.5.0", "2.0.0", STEPS)


def test_chain_gap_rejected():
    with pytest.raises(ValueError, match="migration_chain_gap"):
        UpdatePlan("1.5.0", "1.7.0", steps=(STEPS[1],))


def test_backup_required_before_migration():
    plan = plan_update("1.5.0", "1.7.0", STEPS)
    with pytest.raises(ValueError, match="backup_required"):
        plan.apply_next(lambda step: None)


def test_apply_steps_to_done():
    plan = plan_update("1.5.0", "1.7.0", STEPS)
    plan.record_backup("checkpoint-1")
    applied = []
    while plan.apply_next(lambda step: applied.append(step.name)):
        pass
    assert applied == ["add_usage_table", "index_documents"]
    assert plan.state == "done"


def test_failure_stops_and_resumes_without_rerunning():
    plan = plan_update("1.5.0", "1.7.0", STEPS)
    plan.record_backup("checkpoint-1")
    calls = []

    def flaky(step):
        calls.append(step.name)
        if step.name == "index_documents" and calls.count("index_documents") == 1:
            raise RuntimeError("boom")

    assert plan.apply_next(flaky) == "add_usage_table"
    with pytest.raises(RuntimeError):
        plan.apply_next(flaky)
    assert plan.state == "failed"
    assert plan.apply_next(flaky) == "index_documents"
    assert calls.count("add_usage_table") == 1
    assert plan.state == "done"


def test_session_cache_is_cleared_not_migrated():
    plan = plan_update("1.5.0", "1.7.0", STEPS)
    assert plan.session_cache_action == "clear"


def test_rollback_requires_backup():
    plan = plan_update("1.5.0", "1.7.0", STEPS)
    with pytest.raises(ValueError, match="rollback_requires_backup"):
        plan.rollback()
    plan.record_backup("checkpoint-1")
    plan.rollback()
    assert plan.state == "rolled_back"


def test_no_data_steps_skip_backup():
    step = MigrationStep("ui_only", "1.5.0", "1.6.0", touches_local_database=False)
    plan = UpdatePlan("1.5.0", "1.6.0", steps=(step,))
    assert plan.needs_backup is False
    assert plan.apply_next(lambda s: None) == "ui_only"
