import pytest

from src.billing.infra import BottleneckEvidence, InfraOption, evaluate

CPU = BottleneckEvidence("cpu", observed=95.0, threshold=85.0, samples=30)
FREE = InfraOption("free_tier", 0, addresses=("quota",))
VPS = InfraOption("paid_vps", 3000, addresses=("cpu", "memory"))
MANAGED = InfraOption("managed", 9000, addresses=("cpu", "memory", "disk"))


def run(evidence=(CPU,), options=(FREE, VPS, MANAGED), **kw):
    kw.setdefault("product_ready", True)
    kw.setdefault("monthly_revenue_cents", 10000)
    kw.setdefault("approved_by_vagner", True)
    return evaluate(list(evidence), list(options), **kw)


def test_no_evidence_stays_free_insufficient_data():
    r = run(evidence=())
    assert r["decision"] == "stay_free" and r["reason"] == "insufficient_data"


def test_below_threshold_not_confirmed():
    r = run(evidence=(BottleneckEvidence("cpu", 50.0, 85.0, 30),))
    assert r["decision"] == "stay_free"


def test_zero_samples_not_confirmed():
    r = run(evidence=(BottleneckEvidence("cpu", 99.0, 85.0, 0),))
    assert r["decision"] == "stay_free"


def test_unknown_kind_rejected():
    with pytest.raises(ValueError):
        BottleneckEvidence("network", 1.0, 1.0, 1)


def test_unknown_stage_and_negative_cost_rejected():
    with pytest.raises(ValueError):
        InfraOption("bare_metal", 0)
    with pytest.raises(ValueError):
        InfraOption("paid_vps", -1)


def test_cheapest_covering_option_wins():
    assert run()["option"] == "paid_vps"


def test_free_stage_covering_is_adopted_without_gates():
    quota = BottleneckEvidence("quota", 1000.0, 1000.0, 7)
    r = run(evidence=(quota,), product_ready=False,
            monthly_revenue_cents=0, approved_by_vagner=False)
    assert r["decision"] == "adopt_free"


def test_no_covering_option_stays_free():
    disk = BottleneckEvidence("disk", 95.0, 90.0, 5)
    r = run(evidence=(disk,), options=(FREE, VPS))
    assert r["decision"] == "stay_free"
    assert r["reason"] == "no_option_covers_bottleneck"


def test_paid_deferred_until_product_ready():
    r = run(product_ready=False)
    assert r["decision"] == "defer_paid" and r["reason"] == "product_not_ready"


def test_paid_deferred_without_revenue():
    r = run(monthly_revenue_cents=0)
    assert r["decision"] == "defer_paid" and r["reason"] == "no_revenue"


def test_paid_deferred_when_cost_exceeds_revenue():
    r = run(monthly_revenue_cents=2000)
    assert r["decision"] == "defer_paid"
    assert r["reason"] == "cost_exceeds_revenue"


def test_paid_only_proposed_without_approval():
    r = run(approved_by_vagner=False)
    assert r["decision"] == "propose_paid" and r["reason"] == "awaiting_approval"


def test_paid_adopted_only_when_all_gates_pass():
    r = run()
    assert r["decision"] == "adopt_paid" and r["confirmed_bottlenecks"] == ["cpu"]
