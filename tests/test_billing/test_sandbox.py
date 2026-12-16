"""Sandbox ponta a ponta (issue #240): fake gateway + entitlement #255.

Nenhum teste chama rede, cria conta ou usa segredo real: o segredo e
de teste e o adaptador so opera em modo sandbox.
"""
import pytest

from src.billing.engine import BillingEngine
from src.billing.sandbox import EXTRA_SEAT_PRICE_CENTS, SandboxGateway

SECRET = "test-only-sandbox-secret"


def make():
    engine = BillingEngine(webhook_secret=SECRET)
    return engine, SandboxGateway(engine=engine, webhook_secret=SECRET)


def pay(gw, account="acc1", plan="pessoal", today=10, **kw):
    session = gw.create_checkout(account, plan, today, **kw)
    return session, gw.confirm_payment(session["session_id"], today)


def test_pagamento_sandbox_ponta_a_ponta_libera_plano():
    engine, gw = make()
    assert engine.entitlement("acc1", 10)["plan"] == "gratuito"
    assert not engine.check_quota("acc1", 10, feature_paid=True)["allowed"]
    session, result = pay(gw)
    assert session["hosted_checkout"] and session["card_data_collected"] is False
    assert session["environment"] == "sandbox"
    assert result["processed"] and result["plan"] == "pessoal"
    ent = engine.entitlement("acc1", 10)
    assert ent["plan"] == "pessoal" and ent["status"] == "active"
    assert engine.check_quota("acc1", 10, feature_paid=True)["allowed"]


def test_precos_so_da_configuracao_aprovada():
    _, gw = make()
    assert gw.create_checkout("a", "pessoal", 0)["amount_cents"] == 4990
    emp = gw.create_checkout("a", "empresa", 0)
    assert emp["amount_cents"] == 14990 and emp["seats"] == 5
    plus = gw.create_checkout("a", "empresa_plus", 0)
    assert plus["amount_cents"] == 29990 and plus["seats"] == 15
    extra = gw.create_checkout("a", "empresa", 0, extra_seats=2)
    assert extra["amount_cents"] == 14990 + 2 * EXTRA_SEAT_PRICE_CENTS == 18970
    assert extra["seats"] == 7
    with pytest.raises(ValueError):  # quem chama nao informa valor
        gw.create_checkout("a", "pessoal", 0, amount_cents=1)


def test_webhook_repetido_nao_duplica_nem_estende():
    engine, gw = make()
    session, result = pay(gw, today=10)  # periodo ate o dia 40
    again = gw.deliver(result["event_id"])  # redelivery do gateway
    assert again == {"processed": False, "reason": "duplicate"}
    confirm_again = gw.confirm_payment(session["session_id"], 20)
    assert confirm_again["reason"] == "already_paid"
    assert engine.entitlement("acc1", 40)["plan"] == "pessoal"
    # periodo nao foi estendido pela repeticao: cancelado apos o ciclo
    gw.cancel_subscription("acc1", "pessoal", 41)
    assert engine.entitlement("acc1", 41)["plan"] == "gratuito"


def test_webhook_forjado_nao_libera():
    engine, gw = make()
    session = gw.create_checkout("acc1", "empresa", 10)
    result = gw.confirm_payment(session["session_id"], 10)
    assert result["processed"]
    # payload adulterado apos a assinatura, em conta nova
    engine2, gw2 = make()
    s2 = gw2.create_checkout("acc2", "empresa", 10)
    r2 = gw2.confirm_payment(s2["session_id"], 10, outcome="declined")
    forged = gw2.deliver(r2["event_id"], payload=b'{"plan":"empresa_plus"}')
    assert forged["reason"] == "invalid_signature"
    assert engine2.entitlement("acc2", 10)["plan"] == "gratuito"
    bad_sig = gw.deliver(result["event_id"], signature="0" * 64)
    assert bad_sig["reason"] == "invalid_signature"


def test_cancelamento_revoga_conforme_ciclo():
    engine, gw = make()
    pay(gw, today=10)  # pago ate o dia 40
    result = gw.cancel_subscription("acc1", "pessoal", 20)
    assert result["processed"] and result["period_end_day"] == 40
    assert engine.entitlement("acc1", 40)["plan"] == "pessoal"
    ent = engine.entitlement("acc1", 41)
    assert ent["plan"] == "gratuito" and ent["data_preserved"]
    # cancelamento repetido (mesmo evento) nao muda nada
    assert gw.deliver(result["event_id"])["reason"] == "duplicate"


def test_inadimplencia_tolerancia_e_pagamento_tardio_reativa():
    engine, gw = make()
    pay(gw, today=10)  # periodo ate 40, tolerancia de 7 dias
    assert gw.fail_renewal("acc1", "pessoal", 40)["processed"]
    assert engine.entitlement("acc1", 47)["plan"] == "pessoal"
    ent = engine.entitlement("acc1", 48)
    assert ent["plan"] == "gratuito" and ent["data_preserved"]
    _, result = pay(gw, today=50)  # pagamento tardio reativa
    assert result["processed"]
    assert engine.entitlement("acc1", 50)["plan"] == "pessoal"


def test_pagamento_recusado_nao_libera():
    engine, gw = make()
    session = gw.create_checkout("acc1", "pessoal", 10)
    result = gw.confirm_payment(session["session_id"], 10, outcome="declined")
    assert result["processed"] and result["status"] == "past_due"
    assert engine.entitlement("acc1", 10)["plan"] == "gratuito"


def test_fail_closed_modo_segredo_plano_e_cartao():
    engine, gw = make()
    with pytest.raises(ValueError):  # fake nunca vira producao
        SandboxGateway(engine=engine, webhook_secret=SECRET, mode="production")
    with pytest.raises(ValueError):  # sem segredo nao opera
        SandboxGateway(engine=engine, webhook_secret="")
    for plan in ("gratuito", "trial", "inexistente"):
        with pytest.raises(ValueError):
            gw.create_checkout("a", plan, 0)
    with pytest.raises(ValueError):  # cartao nunca entra
        gw.create_checkout("a", "pessoal", 0, card_number="0000")
    session = gw.create_checkout("a", "pessoal", 0)
    with pytest.raises(ValueError):
        gw.confirm_payment(session["session_id"], 0, cvv="000")
    assert SECRET not in str(gw.audit) and SECRET not in str(engine.audit)


def test_sessao_expirada_e_desconhecida_nao_liberam():
    engine, gw = make()
    session = gw.create_checkout("acc1", "pessoal", 10)
    result = gw.confirm_payment(session["session_id"], 12)
    assert result["reason"] == "session_expired"
    assert engine.entitlement("acc1", 12)["plan"] == "gratuito"
    assert gw.confirm_payment("chk_sandbox_9999", 12)["reason"] == "unknown_session"
    assert gw.deliver("evt_sandbox_9999")["reason"] == "unknown_event"


def test_ids_deterministicos_sem_rede():
    _, gw = make()
    s1 = gw.create_checkout("a", "pessoal", 0)
    s2 = gw.create_checkout("b", "pessoal", 0)
    assert (s1["session_id"], s2["session_id"]) == (
        "chk_sandbox_0001", "chk_sandbox_0002")
