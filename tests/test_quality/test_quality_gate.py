"""Tests for quality rounds / regression gate (issue #242)."""

import pytest

from src.quality.answer_evaluation import CLOUDWALK_CASES
from src.quality.quality_gate import (
    QualityTarget,
    change_target,
    charging_gate,
    detect_regression,
    run_round,
)

GOOD = {
    "cloudwalk-total": ("3.199 transacoes e 391 chargebacks", ["dataset.csv"]),
    "cloudwalk-rate": ("taxa de 12,22%", ["dataset.csv"]),
    "cloudwalk-risk": ("risco de chargeback", ["dataset.csv"]),
}
BAD = {"cloudwalk-rate": ("nao sei", [])}


def test_round_meets_approved_target():
    r = run_round("r1", "v1", CLOUDWALK_CASES, GOOD,
                  target=QualityTarget(0.8, approved_by_owner=True))
    assert r.report["verdict"] == "meets_target"
    assert r.samples == 3


def test_unapproved_target_cannot_pass():
    r = run_round("r1", "v1", CLOUDWALK_CASES, GOOD,
                  target=QualityTarget(0.8, approved_by_owner=False))
    assert r.report["verdict"] == "below_target"
    assert r.report["blocked_reason"] == "target_not_approved_by_owner"


def test_no_samples_is_insufficient_data():
    r = run_round("r1", "v1", CLOUDWALK_CASES, {},
                  target=QualityTarget(0.8, approved_by_owner=True))
    assert r.report["verdict"] == "insufficient_data"
    assert r.mean_score is None


def test_below_target_round():
    r = run_round("r1", "v1", CLOUDWALK_CASES, BAD,
                  target=QualityTarget(0.8, approved_by_owner=True))
    assert r.report["verdict"] == "below_target"


def test_regression_detected_same_dataset():
    t = QualityTarget(0.5, approved_by_owner=True)
    prev = run_round("r1", "v1", CLOUDWALK_CASES, GOOD, target=t)
    cur = run_round("r2", "v1", CLOUDWALK_CASES, BAD, target=t)
    out = detect_regression(prev, cur)
    assert out["verdict"] == "regression"
    assert out["delta"] < 0


def test_no_regression_when_improving():
    t = QualityTarget(0.5, approved_by_owner=True)
    prev = run_round("r1", "v1", CLOUDWALK_CASES, BAD, target=t)
    cur = run_round("r2", "v1", CLOUDWALK_CASES, GOOD, target=t)
    assert detect_regression(prev, cur)["verdict"] == "no_regression"


def test_dataset_change_is_insufficient_data():
    t = QualityTarget(0.5, approved_by_owner=True)
    prev = run_round("r1", "v1", CLOUDWALK_CASES, GOOD, target=t)
    cur = run_round("r2", "v2", CLOUDWALK_CASES, BAD, target=t)
    assert detect_regression(prev, cur)["verdict"] == "insufficient_data"


def test_lowering_target_requires_reason_and_approval():
    cur = QualityTarget(0.8, approved_by_owner=True)
    with pytest.raises(ValueError):
        change_target(cur, 0.6, reason="", approved_by_owner=True)
    with pytest.raises(ValueError):
        change_target(cur, 0.6, reason="dataset mudou", approved_by_owner=False)
    lowered = change_target(cur, 0.6, reason="dataset mudou",
                            approved_by_owner=True)
    assert lowered.minimum == 0.6


def test_raising_target_allowed():
    cur = QualityTarget(0.6, approved_by_owner=True)
    assert change_target(cur, 0.9, reason="", approved_by_owner=True).minimum == 0.9


def test_target_range_validated():
    with pytest.raises(ValueError):
        QualityTarget(1.5)


def test_charging_gate_requires_measured_round():
    gate = charging_gate([], target=QualityTarget(0.8, approved_by_owner=True))
    assert gate["ready"] is False
    assert gate["verdict"] == "insufficient_data"


def test_charging_gate_ready_when_target_met():
    t = QualityTarget(0.8, approved_by_owner=True)
    r = run_round("r1", "v1", CLOUDWALK_CASES, GOOD, target=t)
    gate = charging_gate([r], target=t)
    assert gate["ready"] is True
    assert gate["samples"] == 3
