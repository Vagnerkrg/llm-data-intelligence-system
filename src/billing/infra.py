"""Paid infrastructure evaluation model (issue #215).

Stdlib/provider-neutral model for deciding *whether* paid
infrastructure is justified by an observed bottleneck. Preparation
only, following the recorded decisions:

- free hosting now (lab server + free tiers); VPS only with revenue;
- paid infrastructure only after the product is ready, and only
  with Vagner's explicit approval -- this module never buys,
  provisions or names a mandatory paid service;
- every number (observed metric, threshold, monthly cost, revenue)
  enters as explicit configuration from real measurement, never
  invented here; missing evidence means "insufficient data", not a
  recommendation.
"""

from __future__ import annotations

from dataclasses import dataclass

BOTTLENECK_KINDS = ("cpu", "memory", "disk", "latency", "quota", "availability")
STAGES = ("lab_server", "free_tier", "paid_vps", "managed")
# Stages that cost money and therefore sit behind the approval gate.
PAID_STAGES = ("paid_vps", "managed")


@dataclass
class BottleneckEvidence:
    """One observed bottleneck; values supplied, never invented."""

    kind: str
    observed: float
    threshold: float
    samples: int

    def __post_init__(self) -> None:
        if self.kind not in BOTTLENECK_KINDS:
            raise ValueError(f"unknown bottleneck kind: {self.kind}")
        if self.threshold <= 0:
            raise ValueError("threshold must be positive")
        if self.observed < 0:
            raise ValueError("observed cannot be negative")
        if self.samples < 0:
            raise ValueError("samples cannot be negative")

    @property
    def confirmed(self) -> bool:
        """Confirmed only with samples and observed at/over threshold."""
        return self.samples > 0 and self.observed >= self.threshold


@dataclass
class InfraOption:
    """One candidate stage; monthly cost in BRL cents, configured."""

    stage: str
    monthly_cost_cents: int
    addresses: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.stage not in STAGES:
            raise ValueError(f"unknown stage: {self.stage}")
        if self.monthly_cost_cents < 0:
            raise ValueError("cost cannot be negative")
        unknown = set(self.addresses) - set(BOTTLENECK_KINDS)
        if unknown:
            raise ValueError(f"unknown bottleneck kinds: {sorted(unknown)}")

    @property
    def is_paid(self) -> bool:
        return self.stage in PAID_STAGES


def evaluate(
    evidence: list[BottleneckEvidence],
    options: list[InfraOption],
    *,
    product_ready: bool,
    monthly_revenue_cents: int,
    approved_by_vagner: bool,
) -> dict:
    """Recommend the cheapest stage that addresses confirmed bottlenecks.

    Gates, in order: no confirmed bottleneck -> stay free;
    product not ready -> no paid stage; no revenue -> no paid stage;
    no explicit approval -> paid stage is only a proposal.
    """
    if monthly_revenue_cents < 0:
        raise ValueError("revenue cannot be negative")
    confirmed = sorted({e.kind for e in evidence if e.confirmed})
    if not confirmed:
        return {"decision": "stay_free", "reason": "insufficient_data",
                "confirmed_bottlenecks": [], "option": None}
    covering = [o for o in options if set(confirmed) <= set(o.addresses)]
    if not covering:
        return {"decision": "stay_free", "reason": "no_option_covers_bottleneck",
                "confirmed_bottlenecks": confirmed, "option": None}
    best = min(covering, key=lambda o: o.monthly_cost_cents)
    if not best.is_paid:
        return {"decision": "adopt_free", "reason": "free_stage_covers",
                "confirmed_bottlenecks": confirmed, "option": best.stage}
    if not product_ready:
        return {"decision": "defer_paid", "reason": "product_not_ready",
                "confirmed_bottlenecks": confirmed, "option": best.stage}
    if monthly_revenue_cents <= 0:
        return {"decision": "defer_paid", "reason": "no_revenue",
                "confirmed_bottlenecks": confirmed, "option": best.stage}
    if best.monthly_cost_cents > monthly_revenue_cents:
        return {"decision": "defer_paid", "reason": "cost_exceeds_revenue",
                "confirmed_bottlenecks": confirmed, "option": best.stage}
    if not approved_by_vagner:
        return {"decision": "propose_paid", "reason": "awaiting_approval",
                "confirmed_bottlenecks": confirmed, "option": best.stage}
    return {"decision": "adopt_paid", "reason": "gates_passed",
            "confirmed_bottlenecks": confirmed, "option": best.stage}
