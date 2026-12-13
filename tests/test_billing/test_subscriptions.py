"""Tests for the preparatory subscription model (issue #212)."""

from datetime import datetime, timedelta, timezone

import pytest

from src.billing.subscriptions import (
    GATEWAY_HYPOTHESES,
    Price,
    Subscription,
    gateway_gate,
)

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


def make_sub():
    return Subscription("acct-1", Price("personal", 4990, machine_seats=2))


def test_price_must_be_positive_brl_monthly():
    with pytest.raises(ValueError):
        Price("personal", 0)
    with pytest.raises(ValueError):
        Price("personal", 4990, currency="USD")
    with pytest.raises(ValueError):
        Price("personal", 4990, period="yearly")
    with pytest.raises(ValueError):
        Price("enterprise", 4990)


def test_no_entitlement_before_payment():
    sub = make_sub()
    assert sub.state == "pending_payment"
    assert sub.entitled is False


def test_payment_confirmed_activates_and_sets_period():
    sub = make_sub()
    assert sub.apply_event("evt-1", "payment_confirmed", at=NOW) is True
    assert sub.state == "active"
    assert sub.entitled is True
    assert sub.current_period_end == NOW + timedelta(days=30)


def test_webhook_replay_is_idempotent():
    sub = make_sub()
    sub.apply_event("evt-1", "payment_confirmed", at=NOW)
    end = sub.current_period_end
    assert sub.apply_event("evt-1", "payment_confirmed", at=NOW) is False
    assert sub.current_period_end == end


def test_renewal_extends_from_period_end():
    sub = make_sub()
    sub.apply_event("evt-1", "payment_confirmed", at=NOW)
    sub.apply_event("evt-2", "payment_confirmed", at=NOW + timedelta(days=10))
    assert sub.current_period_end == NOW + timedelta(days=60)


def test_payment_failed_moves_active_to_past_due():
    sub = make_sub()
    sub.apply_event("evt-1", "payment_confirmed", at=NOW)
    sub.apply_event("evt-2", "payment_failed", at=NOW)
    assert sub.state == "past_due"
    assert sub.entitled is False


def test_cancel_and_expire():
    sub = make_sub()
    sub.apply_event("evt-1", "payment_confirmed", at=NOW)
    sub.apply_event("evt-2", "subscription_cancelled", at=NOW)
    assert sub.state == "cancelled"
    sub2 = make_sub()
    sub2.apply_event("evt-1", "payment_confirmed", at=NOW)
    assert sub2.refresh(at=NOW + timedelta(days=31)) == "expired"


def test_unknown_event_and_secret_like_id_rejected():
    sub = make_sub()
    with pytest.raises(ValueError):
        sub.apply_event("evt-1", "chargeback_won", at=NOW)
    with pytest.raises(ValueError):
        sub.apply_event("api_key=abc", "payment_confirmed", at=NOW)


def test_gateway_hypotheses_are_not_approved():
    assert GATEWAY_HYPOTHESES
    assert all(not h["approved"] for h in GATEWAY_HYPOTHESES.values())
    assert gateway_gate("mercado_pago_pf", owner_approved=False)["allowed"] is False
    assert gateway_gate("unknown", owner_approved=True)["allowed"] is False


def test_gateway_gate_requires_owner_approval_and_accountant():
    gate = gateway_gate("asaas_cnpj", owner_approved=True)
    assert gate["allowed"] is True
    assert gate["requires_accountant_check"] is True


def test_machine_seats_for_onpremise():
    assert make_sub().price.machine_seats == 2
    with pytest.raises(ValueError):
        Price("basic", 1990, machine_seats=-1)
