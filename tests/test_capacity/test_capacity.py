"""Capacity planning tests (V1.32 #150)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.capacity.alerts import evaluate_alerts
from src.capacity.config import (
    CapacityConfig,
    load_capacity_config,
    validate_capacity_config,
)
from src.capacity.forecast import forecast_metric
from src.capacity.planner import plan_capacity
from src.capacity.platform import CapacityPlatform
from src.capacity.reports import build_report
from src.capacity.scaling import ScalingController, evaluate_signals
from src.capacity.store import CapacityStore
from src.capacity.telemetry import CapacitySample, utilization

BASE = datetime(2026, 12, 6, tzinfo=timezone.utc)


def sample(hours=0, **kwargs):
    return CapacitySample(
        timestamp=(BASE + timedelta(hours=hours)).isoformat(), **kwargs
    )


def config(**kwargs):
    defaults = dict(
        min_instances=1,
        max_instances=4,
        current_instances=2,
        requests_per_minute_per_instance=100.0,
        cooldown_seconds=300,
    )
    defaults.update(kwargs)
    return CapacityConfig(**defaults)


# --- config -----------------------------------------------------------

def test_config_defaults_are_local_and_free():
    cfg = load_capacity_config({})
    assert cfg.cost_per_instance_hour == 0.0
    assert cfg.monthly_budget == 0.0
    assert cfg.requests_per_minute_per_instance is None
    assert cfg.min_instances == 1 and cfg.max_instances == 4


def test_config_hysteresis_is_enforced():
    cfg = load_capacity_config(
        {"LLM_CAP_SCALE_UP_THRESHOLD": "0.3", "LLM_CAP_SCALE_DOWN_THRESHOLD": "0.9"}
    )
    assert cfg.scale_down_threshold < cfg.scale_up_threshold


def test_config_clamps_current_into_range():
    cfg = load_capacity_config(
        {"LLM_CAP_MIN_INSTANCES": "2", "LLM_CAP_MAX_INSTANCES": "3",
         "LLM_CAP_CURRENT_INSTANCES": "9"}
    )
    assert cfg.current_instances == 3


def test_validate_config_flags_budget_without_cost():
    problems = validate_capacity_config(config(monthly_budget=100.0))
    assert any("cost protection" in p for p in problems)


def test_monthly_cost_uses_declared_numbers_only():
    cfg = config(cost_per_instance_hour=0.5)
    assert cfg.monthly_cost(2) == 0.5 * 2 * 24 * 30
    assert config().monthly_cost(4) == 0.0


# --- telemetry --------------------------------------------------------

def test_sample_unmeasured_metrics_stay_none():
    s = sample(cpu_percent=50)
    assert s.measured() == {"cpu_percent": 50.0}
    assert s.to_dict()["cpu_percent"] == 50.0
    assert "memory_percent" not in s.to_dict()


def test_sample_validation_ranges():
    assert sample(cpu_percent=150).validate()
    assert sample(error_rate=2).validate()
    assert sample(cpu_percent=50, error_rate=0.1).validate() == []


def test_utilization_none_when_unmeasured():
    assert utilization(sample()) is None
    assert utilization(sample(cpu_percent=80, memory_percent=40)) == 0.8


# --- forecast ---------------------------------------------------------

def test_forecast_insufficient_data():
    result = forecast_metric([sample(requests_per_minute=10)], "requests_per_minute")
    assert result.status == "insufficient_data"
    assert result.forecast_24h is None


def test_forecast_linear_growth():
    samples = [sample(hours=h, requests_per_minute=100 + 10 * h) for h in range(5)]
    result = forecast_metric(samples, "requests_per_minute")
    assert result.status == "ok"
    assert result.slope_per_hour == pytest.approx(10.0)
    assert result.forecast_1h == pytest.approx(150.0)


def test_forecast_unexpected_growth():
    samples = [sample(hours=h, requests_per_minute=v)
               for h, v in enumerate([10, 10, 10, 50])]
    assert forecast_metric(samples, "requests_per_minute").unexpected_growth


# --- planner ----------------------------------------------------------

def test_planner_insufficient_without_declared_throughput():
    plan = plan_capacity(config(requests_per_minute_per_instance=None), 500)
    assert plan.status == "insufficient_data"
    assert plan.required_instances is None


def test_planner_insufficient_without_demand():
    assert plan_capacity(config(), None).status == "insufficient_data"


def test_planner_required_instances_with_headroom():
    # demand 140 rpm, 100/instance at 70% target, +30% headroom
    plan = plan_capacity(config(), 140, current_instances=2)
    assert plan.status == "ok"
    assert plan.required_instances == 3  # ceil(140*1.3/70)
    assert plan.utilization_ratio == pytest.approx(0.7)
    assert plan.headroom_ratio == pytest.approx(0.3)


def test_planner_clamps_to_maximum():
    plan = plan_capacity(config(), 100000, current_instances=4)
    assert plan.required_instances == 4
    assert plan.at_maximum


# --- scaling ----------------------------------------------------------

def controller(now=None, **kwargs):
    clock = {"t": 1000.0}
    ctl = ScalingController(config(**kwargs), now_fn=lambda: clock["t"])
    return ctl, clock


def test_scale_out_on_high_pressure():
    ctl, _ = controller()
    decision = ctl.decide(sample(cpu_percent=90))
    assert decision.action == "scale_out"
    assert decision.applied and decision.target_instances == 3
    assert ctl.current_instances == 3


def test_scale_in_when_all_signals_low():
    ctl, _ = controller()
    decision = ctl.decide(sample(cpu_percent=10, memory_percent=20))
    assert decision.action == "scale_in"
    assert decision.target_instances == 1


def test_hold_inside_hysteresis_band():
    ctl, _ = controller()
    assert ctl.decide(sample(cpu_percent=60)).action == "hold"


def test_hold_without_signals_is_insufficient_data():
    ctl, _ = controller()
    decision = ctl.decide(sample())
    assert decision.action == "hold"
    assert "insufficient data" in decision.reasons[0]


def test_cooldown_blocks_second_decision():
    ctl, clock = controller()
    ctl.decide(sample(cpu_percent=90))
    clock["t"] += 60
    decision = ctl.decide(sample(cpu_percent=95))
    assert decision.action == "blocked"
    assert "cooldown" in decision.reasons[-1]


def test_anti_loop_blocks_direction_flip_in_cooldown():
    ctl, clock = controller()
    ctl.decide(sample(cpu_percent=90))
    clock["t"] += 60
    decision = ctl.decide(sample(cpu_percent=5))
    assert decision.action == "blocked"
    assert "anti-loop" in decision.reasons[-1]


def test_never_exceeds_maximum():
    ctl, _ = controller(current_instances=4)
    decision = ctl.decide(sample(cpu_percent=99))
    assert decision.action == "hold"
    assert ctl.current_instances == 4


def test_never_below_minimum():
    ctl, _ = controller(current_instances=1)
    assert ctl.decide(sample(cpu_percent=1)).action == "hold"
    assert ctl.current_instances == 1


def test_cost_protection_blocks_over_budget():
    ctl, _ = controller(cost_per_instance_hour=1.0, monthly_budget=100.0)
    decision = ctl.decide(sample(cpu_percent=90))
    assert decision.action == "blocked"
    assert "cost protection" in decision.reasons[-1]


def test_slo_protection_blocks_scale_in():
    ctl, _ = controller()
    decision = ctl.decide(sample(cpu_percent=10, latency_p95_ms=9000))
    assert decision.action == "blocked"
    assert "SLO protection" in decision.reasons[-1]


def test_freeze_blocks_everything():
    ctl, _ = controller()
    assert ctl.decide(sample(cpu_percent=99), freeze=True).action == "blocked"


def test_rate_limit_blocks_after_hourly_cap():
    ctl, clock = controller(cooldown_seconds=0, max_decisions_per_hour=2,
                            max_instances=10)
    ctl.decide(sample(cpu_percent=90))
    ctl.decide(sample(cpu_percent=90))
    decision = ctl.decide(sample(cpu_percent=90))
    assert decision.action == "blocked"
    assert "rate limit" in decision.reasons[-1]


def test_queue_and_provider_signals():
    cfg = config(provider_rpm_quota=100.0)
    signals = evaluate_signals(
        cfg,
        sample(queue_depth=10, active_executions=2,
               provider_requests_per_minute=90),
    )
    assert signals["queue"] == 1.0
    assert signals["provider"] == pytest.approx(0.9)
    assert signals["resource"] is None


# --- alerts -----------------------------------------------------------

def test_alert_levels():
    cfg = config()
    assert evaluate_alerts(cfg, sample(cpu_percent=96))[0].rule == "capacity_saturation"
    assert evaluate_alerts(cfg, sample(cpu_percent=88))[0].severity == "critical"
    assert evaluate_alerts(cfg, sample(cpu_percent=82))[0].rule == "capacity_high"
    assert evaluate_alerts(cfg, sample(cpu_percent=10)) == []


def test_storage_and_scaling_failure_alerts():
    alerts = evaluate_alerts(
        config(), sample(storage_used_percent=95), scaling_failed=True
    )
    rules = {a.rule for a in alerts}
    assert {"storage_critical", "scaling_failure"} <= rules


# --- store / reports / platform ---------------------------------------

def test_store_roundtrip_and_torn_line(tmp_path):
    store = CapacityStore(str(tmp_path))
    store.add_sample(sample(cpu_percent=50))
    with store.samples_path.open("a") as handle:
        handle.write("{torn\n")
    loaded = store.samples()
    assert len(loaded) == 1 and loaded[0].cpu_percent == 50.0


def test_reports_insufficient_data(tmp_path):
    cfg = config()
    for name in ("daily", "weekly", "monthly", "forecast", "efficiency"):
        assert build_report(cfg, [], [], name)["status"] == "insufficient_data"


def test_window_report_summarizes(tmp_path):
    cfg = config()
    now = datetime.now(timezone.utc)
    samples = [
        CapacitySample(timestamp=now.isoformat(), cpu_percent=50,
                       requests_per_minute=100),
        CapacitySample(timestamp=now.isoformat(), cpu_percent=70,
                       requests_per_minute=140),
    ]
    report = build_report(cfg, samples, [], "daily")
    assert report["status"] == "ok"
    assert report["metrics"]["cpu_percent"]["average"] == 60.0
    assert report["plan"]["status"] == "ok"


def test_platform_analyze_end_to_end(tmp_path):
    cfg = config(data_dir=str(tmp_path))
    platform = CapacityPlatform(cfg)
    assert platform.analyze()["status"] == "insufficient_data"
    result = platform.analyze(sample(cpu_percent=90, requests_per_minute=180))
    assert result["status"] == "ok"
    assert result["decision"]["action"] == "scale_out"
    assert result["plan"]["required_instances"] == 4
    dashboard = platform.dashboard()
    assert dashboard["samples"] == 1
    assert dashboard["monthly_cost_current"] == 0.0


def test_platform_rejects_invalid_sample(tmp_path):
    platform = CapacityPlatform(config(data_dir=str(tmp_path)))
    with pytest.raises(ValueError):
        platform.record_sample(sample(cpu_percent=500))
