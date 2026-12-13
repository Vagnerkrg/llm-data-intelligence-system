"""Tests for SaaS hosting plan (issue #207)."""

import pytest

from src.pwa.hosting import (
    BETA_AI_PROVIDER,
    REQUIRED_SECRET_NAMES,
    HostingPlan,
    ProductionGate,
    hosting_checklist,
)


def _ready_gate() -> ProductionGate:
    return ProductionGate(
        configured_secret_names=REQUIRED_SECRET_NAMES,
        debug_disabled=True,
    )


def test_default_stage_is_free_lab_server():
    plan = HostingPlan()
    assert plan.stage == "lab_server"
    assert plan.is_free


def test_unknown_stage_rejected():
    with pytest.raises(ValueError):
        HostingPlan(stage="dedicated_datacenter")


def test_vps_blocked_without_revenue_and_approval():
    plan = HostingPlan()
    assert not plan.vps_allowed
    assert "no_revenue_yet" in plan.vps_blockers()
    assert "vps_not_approved" in plan.vps_blockers()


def test_vps_blocked_with_revenue_but_no_approval():
    assert not HostingPlan(revenue_started=True).vps_allowed


def test_vps_allowed_only_with_revenue_and_approval():
    plan = HostingPlan(revenue_started=True, owner_approved_vps=True)
    assert plan.vps_allowed
    assert plan.vps_blockers() == ()


def test_gate_blocked_by_default():
    gate = ProductionGate()
    assert not gate.launch_ready
    assert gate.missing_secrets() == REQUIRED_SECRET_NAMES
    assert "debug_enabled" in gate.blockers()


def test_gate_requires_each_secret_by_name():
    gate = ProductionGate(
        configured_secret_names=("GROQ_API_KEY",), debug_disabled=True
    )
    assert gate.missing_secrets() == ("LLM_API_KEY",)
    assert not gate.launch_ready


def test_gate_ready_with_secrets_debug_off_and_groq_free():
    gate = _ready_gate()
    assert gate.ai_provider == BETA_AI_PROVIDER
    assert gate.launch_ready
    assert gate.blockers() == ()


def test_gate_rejects_non_beta_provider():
    gate = ProductionGate(
        configured_secret_names=REQUIRED_SECRET_NAMES,
        debug_disabled=True,
        ai_provider="paid_provider",
    )
    assert not gate.launch_ready
    assert "beta_provider_not_groq_free" in gate.blockers()


def test_checklist_never_carries_secret_values():
    result = hosting_checklist(HostingPlan(), _ready_gate())
    assert result["launch_ready"] is True
    assert result["is_free"] is True
    assert result["required_secret_names"] == REQUIRED_SECRET_NAMES
    assert result["missing_secrets"] == ()
    assert result["vps_allowed"] is False
