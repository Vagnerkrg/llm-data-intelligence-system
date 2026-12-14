"""Tests for production readiness (V1.32 #163)."""
from datetime import datetime, timedelta, timezone

from src.readiness.config import ReadinessConfig
from src.readiness.models import DEFAULT_CHECKS
from src.readiness.platform import ReadinessPlatform


def make(tmp_path, **kw):
    return ReadinessPlatform(ReadinessConfig(
        data_dir=str(tmp_path), **kw))


def pass_all(platform, environment="production", skip=()):
    for check_id, *_ in DEFAULT_CHECKS:
        if check_id in skip:
            continue
        platform.record_evidence(check_id, "pass", environment,
                                 source="test")


def test_no_evidence_is_insufficient_data(tmp_path):
    result = make(tmp_path).evaluate("production")
    assert result["verdict"] == "insufficient data"
    assert result["coverage"] == 0.0
    assert result["checks_passed"] == 0


def test_all_pass_is_ready(tmp_path):
    p = make(tmp_path)
    pass_all(p)
    result = p.evaluate("production")
    assert result["verdict"] == "ready"
    assert result["coverage"] == 1.0
    assert p.gate("production")["allowed"] is True


def test_failing_blocker_blocks(tmp_path):
    p = make(tmp_path)
    pass_all(p, skip=("data.restore_drill",))
    p.record_evidence("data.restore_drill", "fail", "production")
    result = p.evaluate("production")
    assert result["verdict"] == "not_ready"
    assert "data.restore_drill" in result["blockers_open"]


def test_unknown_blocker_blocks_when_coverage_ok(tmp_path):
    p = make(tmp_path, min_coverage=0.5)
    pass_all(p, skip=("deployment.tls",))
    assert p.evaluate("production")["verdict"] == "not_ready"


def test_open_major_blocks_production_not_staging(tmp_path):
    p = make(tmp_path)
    pass_all(p, skip=("operations.runbook",))
    p.record_evidence("operations.runbook", "fail", "production")
    assert p.evaluate("production")["verdict"] == "not_ready"
    pass_all(p, environment="staging", skip=("operations.runbook",))
    p.record_evidence("operations.runbook", "fail", "staging")
    assert p.evaluate("staging")["verdict"] == "ready"


def test_stale_evidence_does_not_count(tmp_path):
    p = make(tmp_path, evidence_max_age_days=30)
    old = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    for check_id, *_ in DEFAULT_CHECKS:
        p.record_evidence(check_id, "pass", "production", timestamp=old)
    result = p.evaluate("production")
    assert result["verdict"] == "insufficient data"
    assert p.report("stale", "production")["stale"]


def test_latest_evidence_wins(tmp_path):
    p = make(tmp_path)
    pass_all(p)
    p.record_evidence("security.auth_enabled", "fail", "production")
    assert p.evaluate("production")["verdict"] == "not_ready"
    p.record_evidence("security.auth_enabled", "pass", "production")
    assert p.evaluate("production")["verdict"] == "ready"


def test_approved_waiver_covers_open_major(tmp_path):
    p = make(tmp_path)
    pass_all(p, skip=("operations.runbook",))
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    p.add_waiver("operations.runbook", "runbook in review", "vagner",
                 future, approved=True)
    assert p.evaluate("production")["verdict"] == "ready"


def test_unapproved_waiver_does_not_count(tmp_path):
    p = make(tmp_path)
    pass_all(p, skip=("operations.runbook",))
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    p.add_waiver("operations.runbook", "x", "vagner", future,
                 approved=False)
    assert p.evaluate("production")["verdict"] == "not_ready"


def test_expired_waiver_does_not_count(tmp_path):
    p = make(tmp_path)
    pass_all(p, skip=("operations.runbook",))
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    p.add_waiver("operations.runbook", "x", "vagner", past, approved=True)
    assert p.evaluate("production")["verdict"] == "not_ready"


def test_evidence_is_per_environment(tmp_path):
    p = make(tmp_path)
    pass_all(p, environment="staging")
    assert p.evaluate("production")["verdict"] == "insufficient data"
    assert p.evaluate("staging")["verdict"] == "ready"


def test_unknown_check_rejected(tmp_path):
    p = make(tmp_path)
    assert "error" in p.record_evidence("nope", "pass", "production")
    assert "error" in p.add_waiver("nope", "r", "o", "2030-01-01")


def test_invalid_status_and_environment_rejected(tmp_path):
    p = make(tmp_path)
    assert "error" in p.record_evidence(
        "deployment.tls", "maybe", "production")
    assert "error" in p.record_evidence(
        "deployment.tls", "pass", "moon")
    assert "error" in p.evaluate("moon")


def test_reports(tmp_path):
    p = make(tmp_path)
    pass_all(p)
    assert p.report("summary", "production")["verdict"] == "ready"
    assert p.report("blockers", "production")["blockers_open"] == []
    cats = p.report("by_category", "production")["by_category"]
    assert cats["security"]["pass"] == 3
    assert len(p.report("checklist", "production")["checks"]) == \
        len(DEFAULT_CHECKS)
    assert "error" in p.report("nope", "production")


def test_cost_is_zero_and_config_env(tmp_path):
    cfg = ReadinessConfig.from_env(
        {"LLM_READINESS_ENVIRONMENT": "staging",
         "LLM_READINESS_MIN_COVERAGE": "0.5"})
    assert cfg.environment == "staging" and cfg.min_coverage == 0.5
    assert make(tmp_path).evaluate("production")["cost"] == 0.0


def test_audit_trail_written(tmp_path):
    p = make(tmp_path)
    p.record_evidence("deployment.tls", "pass", "production")
    actions = [r["action"] for r in p.store.read("audit.jsonl")]
    assert actions == ["evidence"]
