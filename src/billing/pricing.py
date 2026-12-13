"""Pricing proposal model in BRL (issue #213).

Stdlib/provider-neutral model for defining prices in Brazilian
reais from observed real usage, per the approved product plan:

- prices are anchored on the Brazilian market and final amounts
  are only set after testing with real data -- so this module
  never invents a final price; anchor bands and costs enter as
  explicit configuration and every output is a *proposal*;
- a proposal only becomes a sellable price after Vagner's
  explicit approval (``approve`` gate), mirroring the gateway
  gate from issue #212;
- observed usage (questions/month, files, machine seats) comes
  from the auditable usage ledger (issue #198) and plan quotas
  (issue #197), never from guesses.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.billing.subscriptions import PLAN_IDS, Price

CURRENCY = "BRL"
PERIOD = "monthly"


@dataclass(frozen=True)
class AnchorBand:
    """Brazilian-market anchor band for one plan, as configuration.

    Amounts are supplied by whoever configures pricing (market
    research recorded in docs/pricing-brl.md); the model only
    validates shape, it does not assert market facts.
    """

    plan_id: str
    floor_cents: int
    ceiling_cents: int

    def __post_init__(self) -> None:
        if self.plan_id not in PLAN_IDS:
            raise ValueError(f"unknown plan: {self.plan_id}")
        if self.floor_cents <= 0 or self.ceiling_cents < self.floor_cents:
            raise ValueError("anchor band must be positive and ordered")

    def contains(self, amount_cents: int) -> bool:
        return self.floor_cents <= amount_cents <= self.ceiling_cents


@dataclass(frozen=True)
class ObservedUsage:
    """Real usage observed for one account over a month."""

    plan_id: str
    questions: int
    active_files: int
    machine_seats: int = 0

    def __post_init__(self) -> None:
        if self.plan_id not in PLAN_IDS:
            raise ValueError(f"unknown plan: {self.plan_id}")
        if min(self.questions, self.active_files, self.machine_seats) < 0:
            raise ValueError("observed usage cannot be negative")


@dataclass(frozen=True)
class CostModel:
    """Unit costs in BRL cents, supplied as configuration.

    Beta runs on the free Groq tier, so provider cost may be
    zero today; the model keeps it explicit so a paid provider
    or VPS later reprices proposals instead of hiding losses.
    """

    cost_per_question_cents: int = 0
    cost_per_file_cents: int = 0
    cost_per_seat_cents: int = 0
    fixed_monthly_cents: int = 0

    def __post_init__(self) -> None:
        values = (
            self.cost_per_question_cents,
            self.cost_per_file_cents,
            self.cost_per_seat_cents,
            self.fixed_monthly_cents,
        )
        if min(values) < 0:
            raise ValueError("costs cannot be negative")

    def monthly_cost_cents(self, usage: ObservedUsage) -> int:
        return (
            usage.questions * self.cost_per_question_cents
            + usage.active_files * self.cost_per_file_cents
            + usage.machine_seats * self.cost_per_seat_cents
            + self.fixed_monthly_cents
        )


@dataclass(frozen=True)
class PriceProposal:
    """A proposed monthly price; not sellable until approved."""

    plan_id: str
    amount_cents: int
    currency: str = CURRENCY
    period: str = PERIOD
    machine_seats: int = 0
    within_anchor: bool = False
    covers_cost: bool = False
    approved: bool = False

    def __post_init__(self) -> None:
        if self.plan_id not in PLAN_IDS:
            raise ValueError(f"unknown plan: {self.plan_id}")
        if self.amount_cents <= 0:
            raise ValueError("proposal must be positive")
        if self.currency != CURRENCY:
            raise ValueError("prices are in Brazilian reais (BRL)")
        if self.period != PERIOD:
            raise ValueError("subscriptions are monthly")

    @property
    def sellable(self) -> bool:
        """Only an approved, anchored, cost-covering proposal sells."""
        return self.approved and self.within_anchor and self.covers_cost

    def approve(self, *, owner_approved: bool) -> "PriceProposal":
        """Return the approved copy; requires explicit owner approval."""
        if not owner_approved:
            raise ValueError("final price requires Vagner's explicit approval")
        return PriceProposal(
            plan_id=self.plan_id,
            amount_cents=self.amount_cents,
            currency=self.currency,
            period=self.period,
            machine_seats=self.machine_seats,
            within_anchor=self.within_anchor,
            covers_cost=self.covers_cost,
            approved=True,
        )

    def to_price(self) -> Price:
        """Convert to the billing Price (issue #212) once sellable."""
        if not self.sellable:
            raise ValueError("proposal is not sellable yet")
        return Price(
            plan_id=self.plan_id,
            amount_cents=self.amount_cents,
            currency=self.currency,
            period=self.period,
            machine_seats=self.machine_seats,
        )


def propose_price(
    usage: ObservedUsage,
    *,
    anchor: AnchorBand,
    costs: CostModel,
    margin_bps: int,
) -> PriceProposal:
    """Propose a price from observed usage, costs and anchor band.

    Target = monthly cost plus margin, clamped into the anchor
    band. Clamping is reported honestly via ``within_anchor`` /
    ``covers_cost`` instead of silently pretending both hold.
    """
    if anchor.plan_id != usage.plan_id:
        raise ValueError("anchor band must match the usage plan")
    if margin_bps < 0:
        raise ValueError("margin cannot be negative")
    cost = costs.monthly_cost_cents(usage)
    target = cost + (cost * margin_bps) // 10_000
    amount = min(max(target, anchor.floor_cents), anchor.ceiling_cents)
    return PriceProposal(
        plan_id=usage.plan_id,
        amount_cents=amount,
        machine_seats=usage.machine_seats,
        within_anchor=anchor.contains(amount),
        covers_cost=amount >= cost,
    )
