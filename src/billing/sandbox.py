"""Adaptador sandbox provider-neutral de cobranca (issue #240).

Fake gateway deterministico, sem rede, sem conta e sem dinheiro: prova
ponta a ponta o fluxo que o gateway real tera de cumprir depois do gate
(aprovacao explicita do Vagner + contador, ver docs/billing-gateway.md):

    checkout hospedado -> pagamento confirmado -> webhook assinado
    (HMAC) e idempotente -> entitlement do BillingEngine (#255)
    cancelamento/inadimplencia -> revogacao conforme o ciclo (#214)

Regras fail-closed:
- so existe em modo "sandbox"; qualquer outro modo e recusado, logo
  este adaptador nunca cobra de verdade nem substitui o gateway real;
- sem segredo de webhook nao opera (o segredo e de teste, vem de fora,
  nunca e logado nem gravado);
- preco sai somente da configuracao ja aprovada (PLANS do engine +
  acesso extra abaixo); quem chama nao informa valor;
- cartao nunca entra: campos de cartao sao recusados e a sessao de
  checkout e "hospedada" (card_data_collected=False);
- direito de uso so apos webhook de pagamento confirmado processado
  pelo engine; retorno do navegador nao libera nada;
- webhook repetido (redelivery) nao duplica nem estende o periodo.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field

from src.billing.engine import PLANS, BillingEngine

# Configuracao de preco ja aprovada pelo dono (2026-12-14); nao e preco
# novo nem publicacao: so o valor do acesso extra alem dos assentos do
# plano (Pessoal R$ 49,90; Empresa R$ 149,90 ate 5; Empresa+ R$ 299,90
# ate 15 -- esses vivem em PLANS; extra R$ 19,90).
EXTRA_SEAT_PRICE_CENTS = 1990
PAID_PLANS = tuple(p for p, c in PLANS.items() if c["price_cents"] > 0)
FORBIDDEN_FIELDS = ("card", "cvv", "pan", "senha", "password", "secret")
PERIOD_DAYS = 30
SESSION_TTL_DAYS = 1


def _reject_forbidden(fields) -> None:
    for name in fields:
        if any(k in str(name).casefold() for k in FORBIDDEN_FIELDS):
            raise ValueError(f"campo proibido no checkout sandbox: {name}")


@dataclass
class CheckoutSession:
    session_id: str
    account: str
    plan: str
    amount_cents: int
    seats: int
    created_day: int
    expires_day: int
    status: str = "open"  # open|paid|failed|expired
    event_id: str = ""
    currency: str = "BRL"
    environment: str = "sandbox"
    hosted_checkout: bool = True
    card_data_collected: bool = False

    def public(self) -> dict:
        return {
            "session_id": self.session_id, "account": self.account,
            "plan": self.plan, "amount_cents": self.amount_cents,
            "currency": self.currency, "seats": self.seats,
            "status": self.status, "environment": self.environment,
            "hosted_checkout": self.hosted_checkout,
            "card_data_collected": self.card_data_collected,
            "expires_day": self.expires_day,
        }


@dataclass
class WebhookEvent:
    event_id: str
    event_type: str
    account: str
    plan: str
    period_end_day: int
    payload: bytes
    signature: str


@dataclass
class SandboxGateway:
    """Fake gateway deterministico ligado ao BillingEngine existente."""

    engine: BillingEngine
    webhook_secret: str
    mode: str = "sandbox"
    _seq: int = field(default=0, init=False)
    _sessions: dict = field(default_factory=dict, init=False)
    _events: dict = field(default_factory=dict, init=False)
    audit: list = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        if self.mode != "sandbox":
            raise ValueError(
                "adaptador fake so opera em sandbox; gateway real exige "
                "o gate da #240 (aprovacao do Vagner + contador)")
        if not self.webhook_secret:
            raise ValueError("webhook_secret de teste obrigatorio (fail-closed)")

    # -- checkout ------------------------------------------------------
    def create_checkout(self, account, plan, today, extra_seats=0, **kw):
        _reject_forbidden(kw)
        if kw:
            raise ValueError(f"campos nao aceitos no checkout: {sorted(kw)}")
        if not account:
            raise ValueError("account obrigatoria")
        if plan not in PAID_PLANS:
            raise ValueError(f"plano sem checkout pago: {plan}")
        if extra_seats < 0:
            raise ValueError("extra_seats nao pode ser negativo")
        cfg = PLANS[plan]
        self._seq += 1
        session = CheckoutSession(
            session_id=f"chk_sandbox_{self._seq:04d}",
            account=account, plan=plan,
            amount_cents=cfg["price_cents"]
            + extra_seats * EXTRA_SEAT_PRICE_CENTS,
            seats=cfg["seats"] + extra_seats,
            created_day=today, expires_day=today + SESSION_TTL_DAYS)
        self._sessions[session.session_id] = session
        self.audit.append({"action": "checkout_created",
                           "session_id": session.session_id,
                           "account": account, "plan": plan})
        return session.public()

    def confirm_payment(self, session_id, today, outcome="approved", **kw):
        """Simula o fim do checkout hospedado e entrega o webhook.

        outcome="declined" gera payment_failed (inadimplencia). Sessao
        ja paga nao gera evento novo: devolve o evento original, sem
        duplicar direito nem estender periodo.
        """
        _reject_forbidden(kw)
        if kw:
            raise ValueError(f"campos nao aceitos: {sorted(kw)}")
        session = self._sessions.get(session_id)
        if session is None:
            return {"processed": False, "reason": "unknown_session"}
        if session.status == "paid":
            return {"processed": False, "reason": "already_paid",
                    "event_id": session.event_id or None}
        if session.status != "open":
            return {"processed": False, "reason": f"session_{session.status}"}
        if today > session.expires_day:
            session.status = "expired"
            return {"processed": False, "reason": "session_expired"}
        if outcome not in ("approved", "declined"):
            raise ValueError(f"outcome invalido: {outcome}")
        approved = outcome == "approved"
        session.status = "paid" if approved else "failed"
        event = self._make_event(
            "payment_confirmed" if approved else "payment_failed",
            session.account, session.plan,
            period_end_day=today + PERIOD_DAYS)
        session.event_id = event.event_id
        result = self.deliver(event.event_id)
        result.update({"session_id": session_id, "event_id": event.event_id,
                       "amount_cents": session.amount_cents})
        return result

    # -- ciclo de vida ---------------------------------------------------
    def fail_renewal(self, account, plan, today):
        """Renovacao recusada: inadimplencia com tolerancia (#214)."""
        if plan not in PAID_PLANS:
            raise ValueError(f"plano invalido: {plan}")
        event = self._make_event("payment_failed", account, plan,
                                 period_end_day=today)
        result = self.deliver(event.event_id)
        result["event_id"] = event.event_id
        return result

    def cancel_subscription(self, account, plan, today):
        """Cancelamento via webhook assinado; acesso ate o fim do ciclo."""
        if plan not in PAID_PLANS:
            raise ValueError(f"plano invalido: {plan}")
        event = self._make_event("subscription_canceled", account, plan,
                                 period_end_day=today)
        result = self.deliver(event.event_id)
        result["event_id"] = event.event_id
        return result

    # -- webhook ---------------------------------------------------------
    def _make_event(self, event_type, account, plan, period_end_day):
        self._seq += 1
        event_id = f"evt_sandbox_{self._seq:04d}"
        payload = json.dumps(
            {"id": event_id, "type": event_type, "account": account,
             "plan": plan, "period_end_day": period_end_day,
             "environment": "sandbox"},
            sort_keys=True, separators=(",", ":")).encode()
        signature = hmac.new(self.webhook_secret.encode(), payload,
                             hashlib.sha256).hexdigest()
        event = WebhookEvent(event_id, event_type, account, plan,
                             period_end_day, payload, signature)
        self._events[event_id] = event
        return event

    def deliver(self, event_id, payload=None, signature=None):
        """Entrega (ou reentrega) o webhook ao engine.

        payload/signature alternativos existem so para teste de forja:
        o engine valida a assinatura e recusa o que nao confere.
        """
        event = self._events.get(event_id)
        if event is None:
            return {"processed": False, "reason": "unknown_event"}
        result = self.engine.handle_webhook(
            event.account, event.event_id, event.event_type, event.plan,
            event.period_end_day,
            payload if payload is not None else event.payload,
            signature if signature is not None else event.signature)
        self.audit.append({"action": "webhook_delivered",
                           "event_id": event_id,
                           "processed": result.get("processed", False)})
        return result
