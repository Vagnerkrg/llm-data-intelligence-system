"""Tests for the database model (V1.32 #157)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.database.catalog import LOCAL_SERVICES, validate_catalog
from src.database.config import DatabaseConfig
from src.database.governance import validate_governance
from src.database.health import evaluate_health, growth
from src.database.migrations import plan_migration
from src.database.platform import DatabasePlatform
from src.database.reports import REPORT_NAMES, build_report


def test_local_catalog_valid():
    result = validate_catalog(LOCAL_SERVICES)
    assert result["valid"] and not result["warnings"]


def test_public_service_rejected():
    svc = [dict(LOCAL_SERVICES[0], private=False)]
    assert not validate_catalog(svc)["valid"]


def test_cache_never_primary():
    svc = [dict(LOCAL_SERVICES[1], primary_source=True)]
    assert not validate_catalog(svc)["valid"]


def test_unencrypted_rejected():
    svc = [dict(LOCAL_SERVICES[0], encryption_at_rest=False)]
    assert not validate_catalog(svc)["valid"]


def test_migration_plan_ok():
    plan = plan_migration({
        "version": "0001", "rollback": "drop column",
        "validation": ["row count"], "backfill_strategy": "batch",
        "steps": [{"phase": "expand"}, {"phase": "backfill"},
                  {"phase": "validate"}, {"phase": "contract"}]})
    assert plan["valid"] and plan["minimal_downtime"]
    assert plan["executed"] is False


def test_migration_requires_rollback():
    plan = plan_migration({"version": "0002", "validation": ["x"],
                           "steps": [{"phase": "expand"}]})
    assert not plan["valid"]


def test_destructive_migration_needs_approval():
    plan = plan_migration({
        "version": "0003", "rollback": "restore",
        "validation": ["x"],
        "steps": [{"phase": "expand"},
                  {"phase": "contract", "destructive": True}]})
    assert plan["approval_required"]


def test_governance_requires_owner_and_classification():
    result = validate_governance([{"domain": "knowledge"}])
    assert not result["valid"]


def test_governance_deletion_must_be_auditable():
    result = validate_governance([{
        "domain": "artifacts", "owner": "vagner",
        "classification": "internal", "retention_days": 365,
        "deletion": True}])
    assert not result["valid"]


def test_health_insufficient_data():
    assert evaluate_health({}, DatabaseConfig())["status"] == \
        "insufficient data"


def test_health_alerts_from_declared_sample():
    config = DatabaseConfig(monthly_budget=10.0,
                            backup_max_age_hours=24.0)
    result = evaluate_health(
        {"storage_used": 90, "storage_capacity": 100,
         "backup_age_hours": 48, "cost_monthly": 12.0}, config)
    assert result["status"] == "alert"
    assert "storage saturation" in result["alerts"]
    assert "backup too old" in result["alerts"]
    assert "budget exceeded" in result["alerts"]


def test_growth_needs_two_samples():
    assert growth([{"storage_used": 1}], "storage_used")["delta"] is None
    assert growth([{"storage_used": 1}, {"storage_used": 4}],
                  "storage_used")["delta"] == 3


def test_dashboard_local_cost_zero(tmp_path=None):
    platform = DatabasePlatform(
        config=DatabaseConfig(environment="local",
                              data_dir="/tmp/llm-db-test"))
    dash = platform.dashboard()
    assert dash["cost_monthly"] == 0.0
    assert dash["catalog"]["valid"]


def test_reports():
    platform = DatabasePlatform(
        config=DatabaseConfig(data_dir="/tmp/llm-db-test"))
    for name in REPORT_NAMES:
        assert build_report(platform, name)["report"] == name
    assert build_report(platform, "nope")["status"] == "unknown report"
