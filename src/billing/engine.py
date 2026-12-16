"""Recebimentos/paywall (issue #255) - modelo seguro, sem gateway.

Gate do dono: nenhuma conta, cobranca ou preco publicado sem aprovacao
explicita + contador. Aqui so o motor de direitos (entitlement):
fonte unica no servidor, fail-closed, liberacao so apos pagamento
confirmado via webhook assinado e idempotente. Nunca armazena cartao.
Precos aprovados pelo dono entram como configuracao, nao cobranca.
"""
from __future__ import annotations
import hashlib, hmac
from dataclasses import dataclass, field

PLANS = {
    "gratuito": {"price_cents": 0, "questions_month": 20, "seats": 1},
    "trial": {"price_cents": 0, "questions_month": 100, "seats": 1, "days": 30},
    "pessoal": {"price_cents": 4990, "questions_month": 500, "seats": 1},
    "empresa": {"price_cents": 14990, "questions_month": 3000, "seats": 5},
    "empresa_plus": {"price_cents": 29990, "questions_month": 10000, "seats": 15},
}
FORBIDDEN = ("card", "cvv", "pan", "senha", "password", "secret")

@dataclass
class Subscription:
    plan: str = "gratuito"
    status: str = "active"  # active|trialing|past_due|canceled
    period_end_day: int = 0
    grace_days: int = 7
    used_questions: int = 0

class BillingEngine:
    def __init__(self, webhook_secret=None, plans=None):
        self._secret = webhook_secret  # so em memoria/cofre, nunca logado
        self.plans = plans or PLANS
        self._subs = {}
        self._events = set()
        self.audit = []

    def _sub(self, account):
        return self._subs.setdefault(account, Subscription())

    def _audit(self, account, action):
        self.audit.append({"account": account, "action": action})

    def start_trial(self, account, today):
        s = self._sub(account)
        s.plan, s.status = "trial", "trialing"
        s.period_end_day = today + self.plans["trial"]["days"]
        self._audit(account, "trial_started")
        return self.entitlement(account, today)

    def entitlement(self, account, today):
        s = self._sub(account)
        plan = s.plan
        if s.status == "trialing" and today > s.period_end_day:
            plan, s.plan, s.status = "gratuito", "gratuito", "active"
        if s.status == "canceled" and today > s.period_end_day:
            plan = "gratuito"
        if s.status == "past_due" and today > s.period_end_day + s.grace_days:
            plan = "gratuito"  # bloqueia pago, dados preservados
        cfg = self.plans[plan]
        return {"account": account, "plan": plan, "status": s.status,
                "seats": cfg["seats"],
                "questions_month": cfg["questions_month"],
                "data_preserved": True}

    def check_quota(self, account, today, feature_paid=False):
        ent = self.entitlement(account, today)
        s = self._sub(account)
        if feature_paid and ent["plan"] in ("gratuito",):
            return {"allowed": False, "status": 402, "reason": "upgrade_required"}
        if s.used_questions >= ent["questions_month"]:
            return {"allowed": False, "status": 402, "reason": "quota_exceeded"}
        return {"allowed": True, "plan": ent["plan"]}

    def record_use(self, account):
        self._sub(account).used_questions += 1

    def cancel(self, account, today):
        s = self._sub(account); s.status = "canceled"
        self._audit(account, "canceled")
        return self.entitlement(account, today)  # ate fim do periodo

    def mark_past_due(self, account):
        self._sub(account).status = "past_due"
        self._audit(account, "past_due")

    def sign(self, payload: bytes) -> str:
        return hmac.new(self._secret.encode(), payload, hashlib.sha256).hexdigest()

    def handle_webhook(self, account, event_id, event_type, plan,
                       period_end_day, payload: bytes, signature: str):
        """So pagamento confirmado libera. Forjado/replay nao libera."""
        if any(k in event_type.casefold() for k in FORBIDDEN):
            return {"processed": False, "reason": "forbidden_field"}
        if not self._secret or not hmac.compare_digest(
                signature or "", self.sign(payload)):
            return {"processed": False, "reason": "invalid_signature"}
        if event_id in self._events:
            return {"processed": False, "reason": "duplicate"}
        if plan not in self.plans or plan in ("gratuito", "trial"):
            return {"processed": False, "reason": "invalid_plan"}
        if event_type not in ("payment_confirmed", "payment_failed",
                              "subscription_canceled"):
            return {"processed": False, "reason": "unknown_event"}
        self._events.add(event_id)
        if event_type == "payment_confirmed":
            s = self._sub(account)
            s.plan, s.status = plan, "active"
            s.period_end_day = period_end_day
            s.used_questions = 0
            self._audit(account, "payment_confirmed")
            return {"processed": True, "plan": plan}
        if event_type == "payment_failed":
            self.mark_past_due(account)
            return {"processed": True, "status": "past_due"}
        # subscription_canceled: revoga conforme o ciclo (#214) --
        # acesso mantido ate period_end_day ja pago, depois gratuito.
        s = self._sub(account)
        s.status = "canceled"
        self._audit(account, "subscription_canceled")
        return {"processed": True, "status": "canceled",
                "period_end_day": s.period_end_day}
