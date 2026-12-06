"""Tests for monitoring cost accounting (issue #159)."""

import pytest

from src.observability.services.cost import CostTracker


def test_default_prices_are_zero_and_total_is_zero():
    tracker = CostTracker()
    tracker.record("logs", 1000)
    tracker.record("metrics", 500)
    tracker.record("traces", 50)
    tracker.record("storage", 2048)
    tracker.record("monitoring_services", 10)
    report = tracker.report()
    assert report["total_cost"] == 0.0
    assert report["budget"] is None
    assert report["budget_ratio"] is None
    assert report["over_budget"] is False
    assert report["budget_warning"] is False


def test_custom_prices_are_applied():
    tracker = CostTracker()
    tracker.record("logs", 100, unit_price=0.01)
    tracker.record("traces", 10, unit_price=0.05)
    assert tracker.total_cost() == pytest.approx(1.5)


def test_budget_ratio_warning_and_over_budget():
    tracker = CostTracker()
    tracker.set_budget(10.0)
    tracker.record("logs", 80, unit_price=0.10)  # cost 8.0
    report = tracker.report()
    assert report["budget_ratio"] == pytest.approx(0.8)
    assert report["budget_warning"] is True
    assert report["over_budget"] is False
    tracker.record("logs", 30, unit_price=0.10)  # cost 11.0
    report = tracker.report()
    assert report["budget_ratio"] == pytest.approx(1.1)
    assert report["over_budget"] is True


def test_clearing_the_budget_clears_the_ratio():
    tracker = CostTracker()
    tracker.set_budget(10.0)
    tracker.record("logs", 5, unit_price=1.0)
    assert tracker.budget_ratio() == pytest.approx(0.5)
    tracker.set_budget(None)
    assert tracker.budget_ratio() is None


def test_unknown_signal_raises():
    with pytest.raises(ValueError):
        CostTracker().record("nope", 1)


def test_negative_units_or_prices_raise():
    tracker = CostTracker()
    with pytest.raises(ValueError):
        tracker.record("logs", -1)
    with pytest.raises(ValueError):
        tracker.record("logs", 1, unit_price=-0.5)
    with pytest.raises(ValueError):
        tracker.set_budget(-10.0)
