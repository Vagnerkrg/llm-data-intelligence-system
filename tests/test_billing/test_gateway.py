import hashlib
import hmac

import pytest

from src.billing.gateway import (
    GatewayConfig,
    WebhookProcessor,
    checkout_request,
    verify_webhook_signature,
)

SECRETS = ("GATEWAY_API_KEY", "GATEWAY_WEBHOOK_SECRET")


def ready_config(**over):
    base = dict(
        gateway="mercado_pago_pf",
        environment="sandbox",
        owner_approved=True,
        accountant_validated=True,
        price_approved=True,
        configured_secret_names=SECRETS,
    )
    base.update(over)
    return GatewayConfig(**base)


def test_sandbox_ready_with_all_gates():
    assert ready_config().ready


def test_unknown_gateway_rejected():
    with pytest.raises(ValueError):
        GatewayConfig(gateway="stripe")


def test_no_approval_no_account_blockers():
    cfg = GatewayConfig(gateway="asaas_cnpj")
    assert "owner_not_approved" in cfg.blockers()
    assert "accountant_not_validated" in cfg.blockers()
    assert not cfg.ready


def test_production_requires_sandbox_verified():
    cfg = ready_config(environment="production")
    assert "sandbox_not_verified" in cfg.blockers()
    assert ready_config(environment="production", sandbox_verified=True).ready


def test_missing_secrets_by_name_only():
    cfg = ready_config(configured_secret_names=("GATEWAY_API_KEY",))
    assert cfg.blockers() == ("missing_secret:GATEWAY_WEBHOOK_SECRET",)
    assert "GATEWAY_WEBHOOK_SECRET" in str(cfg.public_status())


def test_checkout_hosted_without_card_data():
    req = checkout_request(ready_config(), account_id="acc1",
                           plan_id="pessoal", amount_cents=4900)
    assert req["hosted_checkout"] and req["card_data_collected"] is False
    assert req["currency"] == "BRL"


def test_checkout_fail_closed_when_blocked():
    with pytest.raises(PermissionError):
        checkout_request(GatewayConfig(gateway="mercado_pago_pf"),
                         account_id="a", plan_id="p", amount_cents=100)


def test_checkout_rejects_nonpositive_amount():
    with pytest.raises(ValueError):
        checkout_request(ready_config(), account_id="a", plan_id="p",
                         amount_cents=0)


def test_webhook_signature_hmac():
    payload, secret = b'{"id":1}', b"test-secret"
    sig = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(payload, sig, secret)
    assert not verify_webhook_signature(payload, "0" * 64, secret)
    assert not verify_webhook_signature(b"", sig, secret)


def test_webhook_idempotent_entitlement():
    proc = WebhookProcessor()
    first = proc.apply(event_id="e1", event_type="payment_confirmed",
                       account_id="acc1", signature_valid=True)
    again = proc.apply(event_id="e1", event_type="payment_confirmed",
                       account_id="acc1", signature_valid=True)
    assert first["applied"] and first["entitled"]
    assert again == {"applied": False, "reason": "duplicate_event"}
    assert proc.entitled("acc1")


def test_forged_webhook_never_entitles():
    proc = WebhookProcessor()
    out = proc.apply(event_id="e9", event_type="payment_confirmed",
                     account_id="acc1", signature_valid=False)
    assert out["applied"] is False and not proc.entitled("acc1")


def test_cancel_revokes_entitlement():
    proc = WebhookProcessor()
    proc.apply(event_id="e1", event_type="payment_confirmed",
               account_id="acc1", signature_valid=True)
    proc.apply(event_id="e2", event_type="subscription_canceled",
               account_id="acc1", signature_valid=True)
    assert not proc.entitled("acc1")
