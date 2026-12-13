"""Tests for the FinOps layer (V1.32 #162)."""
import pytest

from src.finops import analysis
from src.finops.config import FinOpsConfig
from src.finops.models import CostRecord, ResourceRecord
from src.finops.platform import FinOpsPlatform
from src.finops.store import FinOpsStore


def cfg(**kw):
    base = dict(monthly_budgets={"development": 0.0, "testing": 0.0,
                                 "staging": 100.0, "production": 1000.0},
                budget_owner="owner", approval_threshold=50.0)
    base.update(kw)
    return FinOpsConfig(**base)


def cost(day, amount, **kw):
    return CostRecord(timestamp=f"2026-12-{day:02d}T00:00:00+00:00",
                      amount=amount, **kw)


def test_undeclared_amount_is_insufficient_data():
    records = [cost(1, None), cost(2, None)]
    assert analysis.total_cost(records) is None
    assert analysis.unit_economics(records)["status"] == "insufficient data"


def test_local_zero_cost_is_real_zero():
    assert analysis.total_cost([cost(1, 0.0)]) == 0.0


def test_allocation_by_environment_and_service():
    records = [cost(1, 10, environment="staging", service="api"),
               cost(1, 5, environment="staging", service="worker"),
               cost(1, 1, environment="development", service="api")]
    assert analysis.allocation(records, "environment")["staging"]["total"] == 15
    assert analysis.allocation(records, "service")["api"]["total"] == 11


def test_unit_economics():
    records = [cost(1, 20, category="ai", tokens=2000, jobs=4,
                    successful_executions=10)]
    unit = analysis.unit_economics(records)
    assert unit["cost_per_successful_execution"] == 2
    assert unit["cost_per_1k_tokens"] == 10
    assert unit["cost_per_job"] == 5


def test_unit_economics_missing_denominator():
    unit = analysis.unit_economics([cost(1, 20)])
    assert unit["cost_per_job"] is None


def test_anomaly_detection():
    records = [cost(d, 10) for d in range(1, 6)] + [cost(6, 40)]
    found = analysis.anomalies(records, 0.5)
    assert [a["day"] for a in found] == ["2026-12-06"]


def test_anomaly_needs_three_days():
    assert analysis.anomalies([cost(1, 10), cost(2, 99)], 0.5) == []


def test_regression_detection():
    records = [cost(d, 10) for d in range(1, 5)] + \
              [cost(d, 20) for d in range(5, 9)]
    result = analysis.regression(records, 0.2, cause="deployment")
    assert result["regression"] is True
    assert result["suspected_cause"] == "deployment"


def test_budget_status_alert_and_forecast():
    records = [cost(1, 85, environment="staging")]
    status = analysis.budget_status(records, cfg(), "2026-12")["staging"]
    assert status["status"] == "alert"
    assert status["used_fraction"] == 0.85
    assert status["forecast_month_total"] == 2550


def test_budget_undeclared_is_insufficient():
    records = [cost(1, 5, environment="development")]
    status = analysis.budget_status(records, cfg(), "2026-12")["development"]
    assert status["status"] == "insufficient data"
    assert status["budget"] is None


def test_idle_detection_all_types():
    resources = [
        ResourceRecord("i-1", "instance", last_used_days_ago=30),
        ResourceRecord("db-1", "database", utilization_percent=1),
        ResourceRecord("c-1", "cache", last_used_days_ago=9),
        ResourceRecord("w-1", "worker", utilization_percent=0),
        ResourceRecord("s-1", "storage", last_used_days_ago=60),
        ResourceRecord("i-2", "instance", last_used_days_ago=0,
                       utilization_percent=80),
    ]
    idle = {r["resource_id"] for r in analysis.idle_resources(resources, cfg())}
    assert idle == {"i-1", "db-1", "c-1", "w-1", "s-1"}


def test_production_always_protected_in_cleanup():
    resources = [ResourceRecord("db-prod", "database",
                                environment="production",
                                last_used_days_ago=90),
                 ResourceRecord("i-dev", "instance",
                                environment="development",
                                last_used_days_ago=90)]
    plan = analysis.cleanup_plan(resources, cfg(), "scheduled")
    assert [a["resource_id"] for a in plan["protected"]] == ["db-prod"]
    assert plan["actions"][0]["action"] == \
        "scheduled_cleanup_after_approval"
    assert plan["executed"] is False
    assert all(a["requires_approval"] for a in plan["actions"])


def test_expired_resource_in_cleanup_plan():
    resources = [ResourceRecord("s-1", "storage", environment="testing",
                                last_used_days_ago=30, expires_in_days=-1)]
    plan = analysis.cleanup_plan(resources, cfg(), "manual")
    assert "expired" in plan["actions"][0]["reasons"]


def test_approval_workflow():
    assert analysis.approval_decision(None, cfg())["approved"] is None
    small = analysis.approval_decision(10, cfg())
    assert small["provision_allowed"] is True
    big = analysis.approval_decision(500, cfg())
    assert big["status"] == "approval_required"
    assert big["provision_allowed"] is False


def test_protection_checks():
    checks = analysis.protection_checks(
        cfg(max_storage_gb=100, max_tokens_per_day=1000),
        instances=99, storage_gb=50, tokens_per_day=5000, workers=2)
    assert checks["unlimited_scaling"]["status"] == "breach"
    assert checks["unbounded_storage"]["status"] == "ok"
    assert checks["excessive_ai_usage"]["status"] == "breach"
    assert checks["worker_growth"]["status"] == "ok"


def test_optimization_never_invents_saving_and_respects_slo():
    records = [cost(1, 10, service="api")]
    resources = [ResourceRecord("i-1", "instance", last_used_days_ago=30)]
    recs = analysis.optimization_recommendations(
        records, resources, cfg(), slo_at_risk=True)
    assert all(r.get("estimated_saving") is None for r in recs)
    assert any(r["type"] == "guardrail" for r in recs)


def test_invalid_records_rejected():
    with pytest.raises(ValueError):
        CostRecord(environment="moon")
    with pytest.raises(ValueError):
        CostRecord(amount=-1)
    with pytest.raises(ValueError):
        ResourceRecord("x", resource_type="rocket")


def test_config_from_env():
    config = FinOpsConfig.from_env({
        "LLM_FINOPS_ENVIRONMENT": "staging",
        "LLM_FINOPS_BUDGET_STAGING": "250",
        "LLM_FINOPS_CURRENCY": "BRL",
    })
    assert config.environment == "staging"
    assert config.budget_for("staging") == 250
    assert config.budget_for("production") == 0.0


def test_platform_dashboard_reports_and_audit(tmp_path):
    platform = FinOpsPlatform(config=cfg(), store=FinOpsStore(str(tmp_path)))
    assert platform.dashboard()["status"] == "insufficient data"
    platform.record_cost({"environment": "staging", "service": "llm",
                          "category": "ai", "amount": 12, "tokens": 3000,
                          "successful_executions": 6,
                          "timestamp": "2026-12-01T00:00:00+00:00"})
    platform.record_resource({"resource_id": "i-1",
                              "last_used_days_ago": 20})
    dash = platform.dashboard()
    assert dash["total_cost"] == 12
    assert dash["unit_economics"]["cost_per_1k_tokens"] == 4
    assert dash["idle_resources"][0]["resource_id"] == "i-1"
    assert platform.report("ai_cost")["total"] == 12
    assert platform.report("cost_by_environment")[
        "by_environment"]["staging"]["total"] == 12
    assert platform.cleanup_plan("manual")["executed"] is False
    assert platform.approval(10)["provision_allowed"] is True
    assert len(platform.store.audit_events()) >= 4
