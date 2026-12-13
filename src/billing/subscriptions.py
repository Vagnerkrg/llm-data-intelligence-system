"""Preparatory subscription billing model (issue #212).

Stdlib/provider-neutral model of payment/subscription integration
for the SaaS app and the on-premise licences. This is preparation
only, per the approved product plan and the 2026-12-13 alignment
audit:

- no gateway account exists and none may be created here;
- Mercado Pago (individual, no company yet) and Asaas (with a
  company registration) are recorded hypotheses, not approvals;
- prices are in Brazilian reais and final amounts are only set
  after testing with real data, so no price is invented here --
  a price must be supplied explicitly as configuration;
- a subscription only grants entitlement after a confirmed paid
  event, and webhook events are idempotent so a replayed event
  never double-activates or double-charges state.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

# Gateway hypotheses from the receiving plan. ``approved`` stays
# False until Vagner explicitly approves creating an account.
GATEWAY_HYPOTHESES = {
    "mercado_pago_pf": {
        "stage": "validation_without_company",
        "approved": False,
    },
    "asaas_cnpj": {
        "stage": "with_company_registration",
        "approved": False,
    },
}

SUBSCRIPTION_STATES = (
    "pending_payment",
    "active",
    "past_due",
    "cancelled",
    "expired",
)

EVENT_TYPES = (
    "payment_confirmed",
    "payment_failed",
    "subscription_cancelled",
    "subscription_expired",
)

PLAN_IDS = ("basic", "personal", "professional")
CONTEXTS = ("personal", "corporate")

# Secrets are referenced by name only, never by value.
REQUIRED_SECRET_NAMES = ("BILLING_WEBHOOK_SECRET",)

_FORBIDDEN = re.compile(
    r"(password|secret|token|api[_-]?key|card[_-]?number|cvv)",
    re.IGNORECASE,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Price:
    """A monthly price in BRL, supplied as explicit configuration."""

    plan_id: str
    amount_cents: int
    currency: str = "BRL"
    period: str = "monthly"
    # On-premise seats included; 0 for app-only plans.
    machine_seats: int = 0

    def __post_init__(self) -> None:
        if self.plan_id not in PLAN_IDS:
            raise ValueError(f"unknown plan: {self.plan_id}")
        if self.amount_cents <= 0:
            raise ValueError("price must be positive; none is invented here")
        if self.currency != "BRL":
            raise ValueError("prices are in Brazilian reais (BRL)")
        if self.period != "monthly":
            raise ValueError("subscriptions are monthly")
        if self.machine_seats < 0:
            raise ValueError("machine_seats cannot be negative")


@dataclass
class Subscription:
    """One account's subscription across personal/corporate contexts."""

    account_id: str
    price: Price
    state: str = "pending_payment"
    current_period_end: datetime | None = None
    _seen_events: set[str] = field(default_factory=set, repr=False)

    def __post_init__(self) -> None:
        if not self.account_id.strip():
            raise ValueError("account_id is required")
        if self.state not in SUBSCRIPTION_STATES:
            raise ValueError(f"unknown state: {self.state}")

    @property
    def entitled(self) -> bool:
        """Entitlement only after a confirmed payment."""
        return self.state == "active"

    def apply_event(
        self,
        event_id: str,
        event_type: str,
        *,
        at: datetime | None = None,
        period_days: int = 30,
    ) -> bool:
        """Apply a gateway webhook event idempotently.

        Returns True when the event changed state, False when it
        was a replay of an already-seen event.
        """
        if event_type not in EVENT_TYPES:
            raise ValueError(f"unknown event type: {event_type}")
        if not event_id.strip() or _FORBIDDEN.search(event_id):
            raise ValueError("event_id must be an opaque identifier")
        if event_id in self._seen_events:
            return False
        self._seen_events.add(event_id)
        moment = at or _now()
        if event_type == "payment_confirmed":
            base = max(moment, self.current_period_end or moment)
            self.current_period_end = base + timedelta(days=period_days)
            self.state = "active"
        elif event_type == "payment_failed":
            if self.state == "active":
                self.state = "past_due"
        elif event_type == "subscription_cancelled":
            self.state = "cancelled"
        elif event_type == "subscription_expired":
            self.state = "expired"
        return True

    def refresh(self, *, at: datetime | None = None) -> str:
        """Expire an active/past-due subscription past its period."""
        moment = at or _now()
        if (
            self.state in ("active", "past_due")
            and self.current_period_end is not None
            and moment > self.current_period_end
        ):
            self.state = "expired"
        return self.state


def gateway_gate(gateway: str, *, owner_approved: bool) -> dict:
    """Gate for creating any real gateway account.

    Never opens on hypothesis alone: it requires the named
    hypothesis plus Vagner's explicit approval, and an accountant
    check of the tax framing recorded in the receiving plan.
    """
    hypothesis = GATEWAY_HYPOTHESES.get(gateway)
    if hypothesis is None:
        return {"allowed": False, "reason": "unknown_gateway"}
    if not owner_approved:
        return {"allowed": False, "reason": "owner_approval_required"}
    return {
        "allowed": True,
        "gateway": gateway,
        "stage": hypothesis["stage"],
        "requires_accountant_check": True,
    }
