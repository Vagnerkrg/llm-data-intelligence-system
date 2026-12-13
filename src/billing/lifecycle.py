"""Billing lifecycle model (issue #214).

Stdlib/provider-neutral model for invoicing, cancellation,
past-due handling and plan downgrade. Preparation only:

- no gateway account, checkout or real charge exists here;
  gateway hypotheses/gate live in subscriptions.py (#212) and
  stay unapproved until Vagner explicitly approves;
- amounts in BRL cents enter as explicit configuration
  (pricing proposal approved in #213), never invented;
- cancellation keeps access until the paid period ends;
  downgrade never deletes usage/history and only applies at
  renewal; past-due keeps a configured grace window before
  entitlement is suspended, without deleting account data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from src.billing.subscriptions import PLAN_IDS

INVOICE_STATES = ("open", "paid", "past_due", "void")
LIFECYCLE_ACTIONS = ("cancel", "downgrade", "reactivate")


@dataclass
class Invoice:
    """One monthly invoice; amount supplied, never invented."""

    invoice_id: str
    plan_id: str
    amount_cents: int
    due_at: datetime
    state: str = "open"
    paid_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.plan_id not in PLAN_IDS:
            raise ValueError(f"unknown plan: {self.plan_id}")
        if self.amount_cents < 0:
            raise ValueError("amount cannot be negative")
        if self.state not in INVOICE_STATES:
            raise ValueError(f"unknown invoice state: {self.state}")

    def mark_paid(self, when: datetime) -> bool:
        """Idempotent: paying a paid invoice changes nothing."""
        if self.state == "paid":
            return False
        if self.state == "void":
            raise ValueError("void invoice cannot be paid")
        self.state = "paid"
        self.paid_at = when
        return True

    def refresh(self, now: datetime, grace_days: int) -> str:
        if grace_days < 0:
            raise ValueError("grace cannot be negative")
        if self.state == "open" and now > self.due_at:
            self.state = "past_due"
        return self.state

    def entitlement(self, now: datetime, grace_days: int) -> bool:
        """Access during grace; suspended only after it ends."""
        self.refresh(now, grace_days)
        if self.state == "paid":
            return True
        if self.state == "open":
            return True
        if self.state == "past_due":
            return now <= self.due_at + timedelta(days=grace_days)
        return False


@dataclass
class Lifecycle:
    """Cancellation/downgrade decisions for one subscription."""

    plan_id: str
    period_end: datetime
    cancelled: bool = False
    pending_plan_id: str | None = None
    history: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.plan_id not in PLAN_IDS:
            raise ValueError(f"unknown plan: {self.plan_id}")

    def cancel(self) -> dict:
        """Cancel at period end; paid access is never cut early."""
        self.cancelled = True
        self.history.append("cancel_scheduled")
        return {"access_until": self.period_end, "refund": "none_modelled"}

    def reactivate(self) -> bool:
        if not self.cancelled:
            return False
        self.cancelled = False
        self.history.append("reactivated")
        return True

    def downgrade(self, new_plan_id: str) -> dict:
        """Downgrade applies at renewal; data/usage preserved."""
        if new_plan_id not in PLAN_IDS:
            raise ValueError(f"unknown plan: {new_plan_id}")
        if PLAN_IDS.index(new_plan_id) >= PLAN_IDS.index(self.plan_id):
            raise ValueError("not a downgrade")
        self.pending_plan_id = new_plan_id
        self.history.append(f"downgrade_to_{new_plan_id}")
        return {"applies_at": self.period_end, "data_preserved": True}

    def apply_renewal(self, new_period_end: datetime) -> str:
        if self.cancelled:
            return "expired"
        if self.pending_plan_id:
            self.plan_id = self.pending_plan_id
            self.pending_plan_id = None
        self.period_end = new_period_end
        return "active"
