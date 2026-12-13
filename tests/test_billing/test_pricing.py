"""Tests for the BRL pricing proposal model (issue #213)."""

import pytest

from src.billing.pricing import (
    AnchorBand,
    CostModel,
    ObservedUsage,
    PriceProposal,
    propose_price,
)

ANCHOR = AnchorBand(plan_id="personal", floor_cents=2900, ceiling_cents=9900)
USAGE = ObservedUsage(
    plan_id="personal", questions=200, active_files=10, machine_seats=1
)
COSTS = CostModel(
    cost_per_question_cents=5,
    cost_per_file_cents=10,
    cost_per_seat_cents=500,
    fixed_monthly_cents=1000,
)


def test_anchor_band_validation():
    with pytest.raises(ValueError):
        AnchorBand(plan_id="nope", floor_cents=1, ceiling_cents=2)
    with pytest.raises(ValueError):
        AnchorBand(plan_id="basic", floor_cents=200, ceiling_cents=100)
    assert ANCHOR.contains(2900)
    assert not ANCHOR.contains(2899)


def test_observed_usage_validation():
    with pytest.raises(ValueError):
        ObservedUsage(plan_id="basic", questions=-1, active_files=0)


def test_monthly_cost_from_observed_usage():
    # 200*5 + 10*10 + 1*500 + 1000 = 2600
    assert COSTS.monthly_cost_cents(USAGE) == 2600


def test_proposal_clamps_to_anchor_floor():
    proposal = propose_price(USAGE, anchor=ANCHOR, costs=COSTS, margin_bps=0)
    assert proposal.amount_cents == ANCHOR.floor_cents
    assert proposal.within_anchor
    assert proposal.covers_cost
    assert not proposal.sellable  # not approved yet


def test_proposal_cost_plus_margin_inside_band():
    costs = CostModel(fixed_monthly_cents=4000)
    proposal = propose_price(USAGE, anchor=ANCHOR, costs=costs, margin_bps=2500)
    assert proposal.amount_cents == 5000
    assert proposal.within_anchor and proposal.covers_cost


def test_proposal_above_ceiling_reports_not_covering_cost():
    costs = CostModel(fixed_monthly_cents=20000)
    proposal = propose_price(USAGE, anchor=ANCHOR, costs=costs, margin_bps=0)
    assert proposal.amount_cents == ANCHOR.ceiling_cents
    assert proposal.within_anchor
    assert not proposal.covers_cost
    assert not proposal.approve(owner_approved=True).sellable


def test_approval_requires_owner():
    proposal = propose_price(USAGE, anchor=ANCHOR, costs=COSTS, margin_bps=0)
    with pytest.raises(ValueError):
        proposal.approve(owner_approved=False)


def test_approved_proposal_becomes_billing_price():
    proposal = propose_price(USAGE, anchor=ANCHOR, costs=COSTS, margin_bps=0)
    approved = proposal.approve(owner_approved=True)
    assert approved.sellable
    price = approved.to_price()
    assert price.plan_id == "personal"
    assert price.amount_cents == proposal.amount_cents
    assert price.currency == "BRL"
    assert price.machine_seats == 1


def test_unapproved_proposal_cannot_become_price():
    proposal = propose_price(USAGE, anchor=ANCHOR, costs=COSTS, margin_bps=0)
    with pytest.raises(ValueError):
        proposal.to_price()


def test_proposal_rejects_non_brl_and_non_monthly():
    with pytest.raises(ValueError):
        PriceProposal(plan_id="basic", amount_cents=100, currency="USD")
    with pytest.raises(ValueError):
        PriceProposal(plan_id="basic", amount_cents=100, period="yearly")


def test_anchor_must_match_usage_plan():
    other = AnchorBand(plan_id="basic", floor_cents=100, ceiling_cents=200)
    with pytest.raises(ValueError):
        propose_price(USAGE, anchor=other, costs=COSTS, margin_bps=0)
