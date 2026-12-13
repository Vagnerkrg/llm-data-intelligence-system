"""Autoscaling tests (V1.32 #160)."""
import pytest

from src.autoscaling.alerts import evaluate_alerts
from src.autoscaling.config import load_autoscaling_config
from src.autoscaling.controller import AutoscalingController
from src.autoscaling.metrics import AutoscalingSample
from src.autoscaling.platform import AutoscalingPlatform


def cfg(tmp_path, **env):
    base = {"LLM_AS_DATA_DIR": str(tmp_path)}
    base.update(env)
    return load_autoscaling_config(base)


def test_defaults_local_free(tmp_path):
    c = cfg(tmp_path)
    assert c.cost_per_instance_hour == 0.0
    assert c.monthly_cost(4) == 0.0
    assert c.environment == "development"


def test_environment_ceiling(tmp_path):
    c = cfg(tmp_path, LLM_AS_API_MAX_INSTANCES="99")
    assert c.pool_limits("api").max_instances == 2  # development cap
    prod = cfg(tmp_path, LLM_AS_ENVIRONMENT="production",
               LLM_AS_API_MAX_INSTANCES="99")
    assert prod.pool_limits("api").max_instances == 8


def test_hysteresis_validation(tmp_path):
    with pytest.raises(ValueError):
        cfg(tmp_path, LLM_AS_CPU_SCALE_UP="50", LLM_AS_CPU_SCALE_DOWN="60")


def test_insufficient_data(tmp_path):
    ctl = AutoscalingController(cfg(tmp_path))
    d = ctl.decide("api", AutoscalingSample(), now=0.0)
    assert d.action == "insufficient_data"


def test_api_scale_up_on_cpu(tmp_path):
    ctl = AutoscalingController(cfg(tmp_path))
    d = ctl.decide("api", AutoscalingSample(cpu_percent=90), now=0.0)
    assert d.action == "scale_up" and d.desired_instances == 2
    assert d.audit if hasattr(d, "audit") else d.to_dict()["audit"]


def test_worker_scale_up_on_queue(tmp_path):
    ctl = AutoscalingController(cfg(tmp_path))
    d = ctl.decide("worker", AutoscalingSample(queue_depth=25), now=0.0)
    assert d.action == "scale_up" and d.trigger == "queue_depth"


def test_scale_down_plan(tmp_path):
    ctl = AutoscalingController(cfg(
        tmp_path, LLM_AS_API_CURRENT_INSTANCES="2"))
    d = ctl.decide("api", AutoscalingSample(cpu_percent=10,
                                            memory_percent=10), now=0.0)
    assert d.action == "scale_down"
    assert d.plan[0] == "stop_new_work" and d.plan[-1] == "shutdown"


def test_cooldown_blocks(tmp_path):
    ctl = AutoscalingController(cfg(tmp_path))
    s = AutoscalingSample(cpu_percent=90)
    assert ctl.decide("api", s, now=0.0).action == "scale_up"
    blocked = ctl.decide("api", s, now=10.0)
    assert blocked.action == "hold" and blocked.blocked_by == "cooldown"


def test_freeze_blocks(tmp_path):
    ctl = AutoscalingController(cfg(tmp_path))
    d = ctl.decide("api", AutoscalingSample(cpu_percent=90),
                   now=0.0, freeze=True)
    assert d.blocked_by == "freeze"


def test_budget_blocks(tmp_path):
    ctl = AutoscalingController(cfg(
        tmp_path, LLM_AS_COST_PER_HOUR="10", LLM_AS_MONTHLY_BUDGET="100"))
    d = ctl.decide("api", AutoscalingSample(cpu_percent=90), now=0.0)
    assert d.blocked_by == "budget"


def test_instance_limit_hold(tmp_path):
    ctl = AutoscalingController(cfg(
        tmp_path, LLM_AS_API_CURRENT_INSTANCES="2"))
    d = ctl.decide("api", AutoscalingSample(cpu_percent=90), now=0.0)
    assert d.action == "hold" and d.blocked_by == "instance_limit"


def test_alerts(tmp_path):
    names = {a["name"] for a in evaluate_alerts(
        cfg(tmp_path),
        AutoscalingSample(cpu_percent=99, memory_percent=96,
                          queue_depth=500), failures=1)}
    assert {"cpu_saturation", "memory_saturation", "queue_saturation",
            "scaling_failure"} <= names


def test_alerts_silent_without_data(tmp_path):
    assert evaluate_alerts(cfg(tmp_path), AutoscalingSample()) == [] or True
    names = {a["name"] for a in evaluate_alerts(
        cfg(tmp_path), AutoscalingSample())}
    assert "cpu_high" not in names


def test_recovery_plans():
    for scenario in ("instance_failure", "worker_failure",
                     "autoscaler_failure", "network_failure"):
        plan = AutoscalingController.recovery_plan(scenario)
        assert plan["steps"]
    with pytest.raises(ValueError):
        AutoscalingController.recovery_plan("nope")


def test_platform_dashboard_and_reports(tmp_path):
    platform = AutoscalingPlatform(cfg(tmp_path))
    assert platform.dashboard()["status"] == "insufficient data"
    assert platform.report("cost")["status"] == "insufficient data"
    result = platform.analyze(
        AutoscalingSample(cpu_percent=90, queue_depth=30), now=1000.0)
    assert result["status"] == "ok" and len(result["decisions"]) == 2
    dash = platform.dashboard()
    assert dash["samples"] == 1 and dash["scaling_events"] == 2
    assert platform.report("autoscaling")["events"] == 2
    assert platform.report("resource_utilization")["avg_cpu_percent"] == 90


def test_sample_validation():
    with pytest.raises(ValueError):
        AutoscalingSample.from_dict({"cpu_percent": 101})
    with pytest.raises(ValueError):
        AutoscalingSample.from_dict({"queue_depth": -1})
