"""Tests for business continuity (V1.32 #161). Stdlib only."""
from __future__ import annotations

import tempfile
from pathlib import Path

from src.bc.activation import (assign_roles, evaluate_activation,
                               return_to_operation)
from src.bc.bia import analyse_impact
from src.bc.comms import draft_update
from src.bc.config import BusinessContinuityConfig
from src.bc.dependencies import affected_functions, map_dependencies
from src.bc.platform import BusinessContinuityPlatform
from src.bc.reports import build_report


def _platform(tmp: str) -> BusinessContinuityPlatform:
    return BusinessContinuityPlatform(BusinessContinuityConfig(
        data_dir=tmp, activation_threshold_minutes=30,
        update_interval_minutes=60))


def test_bia_without_declared_inputs_is_insufficient_data():
    result = analyse_impact([{"name": "ask"}])
    assert result["functions"][0]["impact"] == "insufficient data"
    assert result["functions"][0]["score"] is None
    assert analyse_impact([])["status"] == "insufficient data"


def test_bia_ranks_by_declared_impact():
    result = analyse_impact([
        {"name": "reports", "max_tolerable_downtime_hours": 48},
        {"name": "ask", "max_tolerable_downtime_hours": 0.5,
         "downtime_cost_per_hour": 100, "users_affected": 50}])
    assert result["functions"][0]["name"] == "ask"
    assert result["critical"] == ["ask"]


def test_dependencies_flag_single_points_of_failure():
    result = map_dependencies([
        {"name": "postgres", "kind": "internal", "functions": ["ask"]},
        {"name": "llm-provider", "kind": "external", "functions": ["ask"],
         "fallback": "local hash embeddings"}])
    assert [s["dependency"] for s in result["single_points_of_failure"]] \
        == ["postgres"]
    assert map_dependencies([])["status"] == "insufficient data"


def test_affected_functions_and_unknown_dependency():
    deps = [{"name": "redis", "functions": ["ingestion"]}]
    assert affected_functions(deps, "redis")["functions_affected"] \
        == ["ingestion"]
    assert affected_functions(deps, "nope")["status"] \
        == "insufficient data"


def test_activation_critical_with_functions_down():
    result = evaluate_activation("critical", None, None, ["ask"])
    assert result["activate"] is True


def test_activation_threshold_and_undeclared_threshold():
    assert evaluate_activation("major", 45, 30, [])["activate"] is True
    assert evaluate_activation("major", 10, 30, [])["activate"] is False
    undeclared = evaluate_activation("major", 10, None, [])
    assert undeclared["activate"] is None
    assert undeclared["status"] == "insufficient data"
    assert evaluate_activation("bogus", 1, 1, [])["status"] \
        == "insufficient data"


def test_roles_report_unassigned_as_gaps():
    result = assign_roles({"incident_lead": "Vagner"})
    assert result["status"] == "gaps"
    assert "technical_lead" in result["unassigned"]
    full = assign_roles({r: "x" for r in
                         ("incident_lead", "technical_lead",
                          "communications_lead", "scribe")})
    assert full["status"] == "ok" and full["unassigned"] == []


def test_draft_never_invents_facts_and_needs_approval():
    result = draft_update("customers", "major", "", ["ask"])
    assert result["requires_human_approval"] is True
    assert "under investigation" in result["text"]
    assert "insufficient data" in result["text"]  # no interval declared
    assert draft_update("bogus", "major", "x", [])["status"] == "failed"


def test_return_to_operation_checklist():
    partial = return_to_operation(["incident timeline recorded"])
    assert partial["ready"] is False and partial["pending"]
    from src.bc.activation import RETURN_CHECKLIST
    assert return_to_operation(list(RETURN_CHECKLIST))["ready"] is True


def test_platform_records_events_and_dashboard_cost_zero():
    with tempfile.TemporaryDirectory() as tmp:
        platform = _platform(tmp)
        platform.activation("critical", 40, ["ask"])
        platform.draft("internal", "critical", "api down", ["ask"], "Vagner")
        dash = platform.dashboard()
        assert dash["cost"] == 0.0
        assert dash["activations_recommended"] == 1
        assert platform.metrics()["status"] == "ok"


def test_platform_metrics_without_events_is_insufficient_data():
    with tempfile.TemporaryDirectory() as tmp:
        assert _platform(tmp).metrics()["status"] == "insufficient data"


def test_plan_report_references_dr_without_duplicating():
    with tempfile.TemporaryDirectory() as tmp:
        report = build_report(_platform(tmp), "plan")
        assert "#152" in report["note"]
        assert build_report(_platform(tmp), "bogus")["status"] == "failed"


def test_config_from_env_defaults(monkeypatch=None):
    config = BusinessContinuityConfig()
    assert config.activation_threshold_minutes is None
    assert "ask" in config.functions
    assert Path("data/bc") == Path(config.data_dir)
