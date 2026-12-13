"""Tests for the PWA plan/limits/upgrade screen model (issue #205)."""

from src.accounts.plans import DEFAULT_PLANS
from src.pwa.plan_screen import (
    LimitUsage,
    build_plan_screen,
    change_notice,
    upgrade_options,
    validate_plan_change,
)


def test_limit_ok_warning_exceeded():
    assert LimitUsage("questions_per_month", 10, 50).state == "ok"
    assert LimitUsage("questions_per_month", 40, 50).state == "warning"
    assert LimitUsage("questions_per_month", 50, 50).state == "exceeded"


def test_unlimited_limit_is_always_ok():
    item = LimitUsage("active_files", 9999, None)
    assert item.state == "ok" and item.unlimited
    assert item.label() == "9999 / ilimitado"


def test_ratio_caps_at_one():
    assert LimitUsage("active_files", 10, 3).ratio == 1.0


def test_build_screen_from_basic_plan():
    screen = build_plan_screen(DEFAULT_PLANS["basic"], active_files=3,
                               questions_used=10)
    assert screen.current_plan == "basic"
    assert screen.needs_attention is True  # files at cap
    dims = {item.dimension for item in screen.limits}
    assert dims == {"active_files", "file_size_bytes",
                    "questions_per_month"}


def test_build_screen_no_attention_when_within_caps():
    screen = build_plan_screen(DEFAULT_PLANS["personal"], active_files=2,
                               questions_used=10)
    assert screen.needs_attention is False


def test_upgrade_options_above_current_only():
    names = [p.name for p in upgrade_options("basic", DEFAULT_PLANS)]
    assert names == ["personal", "professional"]
    assert upgrade_options("professional", DEFAULT_PLANS) == []
    assert upgrade_options("desconhecido", DEFAULT_PLANS) == []


def test_validate_change_owner_only():
    errors = validate_plan_change("basic", "personal", DEFAULT_PLANS,
                                  is_owner=False)
    assert errors and "dono" in errors[0]


def test_validate_change_unknown_and_same_plan():
    assert validate_plan_change("basic", "ouro", DEFAULT_PLANS)
    assert validate_plan_change("basic", "basic", DEFAULT_PLANS)
    assert validate_plan_change("basic", "personal", DEFAULT_PLANS) == []


def test_downgrade_notice_never_deletes():
    notice = change_notice("professional", "basic")
    assert "nada e apagado" in notice
    assert "novos limites" in change_notice("basic", "personal")


def test_member_cannot_request_change():
    screen = build_plan_screen(DEFAULT_PLANS["basic"], active_files=0,
                               questions_used=0, is_owner=False)
    assert screen.can_request_change is False
