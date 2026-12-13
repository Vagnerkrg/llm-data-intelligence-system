from datetime import datetime, timedelta, timezone

import pytest

from src.billing.lifecycle import Invoice, Lifecycle

NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


def inv(**kw):
    return Invoice("inv-1", "personal", 4990, NOW, **kw)


def test_invoice_amount_configured_not_invented():
    assert inv().amount_cents == 4990

def test_unknown_plan_rejected():
    with pytest.raises(ValueError):
        Invoice("i", "gold", 1, NOW)

def test_negative_amount_rejected():
    with pytest.raises(ValueError):
        Invoice("i", "personal", -1, NOW)

def test_mark_paid_idempotent():
    i = inv(); assert i.mark_paid(NOW) is True
    assert i.mark_paid(NOW) is False and i.state == "paid"

def test_void_cannot_be_paid():
    with pytest.raises(ValueError):
        inv(state="void").mark_paid(NOW)

def test_past_due_after_due():
    i = inv(); assert i.refresh(NOW + timedelta(days=1), 7) == "past_due"

def test_grace_keeps_entitlement_then_suspends():
    i = inv()
    assert i.entitlement(NOW + timedelta(days=3), 7) is True
    assert i.entitlement(NOW + timedelta(days=8), 7) is False

def test_paid_entitlement():
    i = inv(); i.mark_paid(NOW)
    assert i.entitlement(NOW + timedelta(days=30), 0) is True

def test_cancel_keeps_access_until_period_end():
    lc = Lifecycle("professional", NOW + timedelta(days=20))
    out = lc.cancel(); assert out["access_until"] == NOW + timedelta(days=20)

def test_reactivate():
    lc = Lifecycle("personal", NOW); lc.cancel()
    assert lc.reactivate() is True and lc.cancelled is False

def test_downgrade_at_renewal_preserves_data():
    lc = Lifecycle("professional", NOW)
    out = lc.downgrade("basic")
    assert out["data_preserved"] is True and lc.plan_id == "professional"
    assert lc.apply_renewal(NOW + timedelta(days=30)) == "active"
    assert lc.plan_id == "basic"

def test_upgrade_is_not_downgrade():
    with pytest.raises(ValueError):
        Lifecycle("basic", NOW).downgrade("professional")

def test_cancelled_renewal_expires():
    lc = Lifecycle("personal", NOW); lc.cancel()
    assert lc.apply_renewal(NOW + timedelta(days=30)) == "expired"
