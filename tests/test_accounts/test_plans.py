"""Tests for plans and per-account quotas (issue #197)."""

from datetime import datetime, timezone

import pytest

from src.accounts.plans import (
    DEFAULT_PLANS,
    Plan,
    QuotaError,
    QuotaExceededError,
    QuotaService,
    UnknownPlanError,
)

MB = 1024 * 1024
DEC = datetime(2026, 12, 12, tzinfo=timezone.utc)
JAN = datetime(2027, 1, 3, tzinfo=timezone.utc)


def test_default_plan_is_basic_with_small_free_caps():
    svc = QuotaService()
    plan = svc.plan_for("acc-1")
    assert plan.name == "basic"
    assert plan.max_active_files == 3
    assert plan.max_file_bytes == 5 * MB
    assert plan.max_questions_per_month == 50


def test_file_size_cap_is_enforced():
    svc = QuotaService()
    with pytest.raises(QuotaExceededError) as exc:
        svc.register_file("acc-1", "big.xlsx", 6 * MB)
    assert exc.value.dimension == "file_size"


def test_active_files_cap_and_unregister_frees_slot():
    svc = QuotaService()
    for i in range(3):
        svc.register_file("acc-1", f"f{i}", MB)
    with pytest.raises(QuotaExceededError) as exc:
        svc.register_file("acc-1", "f3", MB)
    assert exc.value.dimension == "active_files"
    assert svc.unregister_file("acc-1", "f0") is True
    svc.register_file("acc-1", "f3", MB)
    assert svc.unregister_file("acc-1", "missing") is False


def test_duplicate_file_registration_is_refused():
    svc = QuotaService()
    svc.register_file("acc-1", "a.csv", MB)
    with pytest.raises(QuotaError):
        svc.register_file("acc-1", "a.csv", MB)


def test_questions_quota_and_monthly_reset():
    svc = QuotaService(
        plans={
            "basic": Plan("basic", 3, 5 * MB, 2),
        }
    )
    assert svc.record_question("acc-1", DEC) == 1
    assert svc.record_question("acc-1", DEC) == 2
    with pytest.raises(QuotaExceededError) as exc:
        svc.record_question("acc-1", DEC)
    assert exc.value.dimension == "questions_per_month"
    # New calendar month resets the counter.
    assert svc.record_question("acc-1", JAN) == 1


def test_upgrade_raises_caps_and_keeps_usage():
    svc = QuotaService()
    for i in range(3):
        svc.register_file("acc-1", f"f{i}", MB)
    svc.assign_plan("acc-1", "personal")
    svc.register_file("acc-1", "f3", 40 * MB)
    snap = svc.usage_snapshot("acc-1", DEC)
    assert snap["plan"] == "personal"
    assert snap["active_files"] == 4


def test_downgrade_keeps_files_but_blocks_new_above_cap():
    svc = QuotaService()
    svc.assign_plan("acc-1", "personal")
    for i in range(5):
        svc.register_file("acc-1", f"f{i}", MB)
    svc.assign_plan("acc-1", "basic")
    assert svc.usage_snapshot("acc-1", DEC)["active_files"] == 5
    with pytest.raises(QuotaExceededError):
        svc.register_file("acc-1", "new", MB)


def test_unlimited_dimensions_never_block():
    svc = QuotaService()
    svc.assign_plan("acc-1", "professional")
    for i in range(20):
        svc.register_file("acc-1", f"f{i}", 90 * MB)
        svc.record_question("acc-1", DEC)
    snap = svc.usage_snapshot("acc-1", DEC)
    assert snap["max_active_files"] is None
    assert snap["max_questions_per_month"] is None


def test_unknown_plan_and_invalid_plan_values():
    svc = QuotaService()
    with pytest.raises(UnknownPlanError):
        svc.assign_plan("acc-1", "enterprise-ultra")
    with pytest.raises(ValueError):
        Plan("broken", 0, MB, 10)
    assert set(DEFAULT_PLANS) == {"basic", "personal", "professional"}
