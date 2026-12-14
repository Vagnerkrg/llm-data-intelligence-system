"""Tests for the V1.32 release gate (issue #164)."""
from datetime import datetime, timedelta, timezone

import pytest

from src.release.catalog import catalog
from src.release.config import CHECKLIST, ReleaseConfig
from src.release.platform import ReleasePlatform
from src.release.store import ReleaseStore


@pytest.fixture()
def platform(tmp_path):
    config = ReleaseConfig(data_dir=str(tmp_path))
    return ReleasePlatform(config=config, store=ReleaseStore(str(tmp_path)))


def _pass_all(platform, timestamp=""):
    for mod in catalog():
        for item in CHECKLIST:
            platform.record_evidence(mod["issue"], item, "pass",
                                     source="test", timestamp=timestamp)


def test_catalog_covers_v132_modules(platform):
    issues = {m["issue"] for m in platform.catalog()["modules"]}
    assert {150, 151, 152, 156, 157, 158, 159, 160, 161, 162,
            163, 164} <= issues


def test_no_evidence_is_not_ready_insufficient_data(platform):
    gate = platform.gate()
    assert gate["status"] == "NOT READY"
    assert gate["reason"] == "insufficient data"
    assert gate["allowed"] is False
    assert gate["coverage"] == 0.0


def test_all_evidence_passing_is_ready(platform):
    _pass_all(platform)
    gate = platform.gate()
    assert gate["status"] == "READY"
    assert gate["allowed"] is True
    assert gate["coverage"] == 1.0


def test_one_failing_item_blocks_release(platform):
    _pass_all(platform)
    platform.record_evidence(158, "ci_green", "fail", source="ci")
    ev = platform.evaluate()
    assert ev["status"] == "NOT READY"
    assert 158 in ev["critical_failing"]


def test_open_critical_blocker_blocks_release(platform):
    _pass_all(platform)
    platform.record_blocker("staging deploy red", issue=190)
    assert platform.gate()["status"] == "NOT READY"
    assert platform.evaluate()["open_critical_blockers"] == 1


def test_closed_blocker_does_not_block(platform):
    _pass_all(platform)
    platform.record_blocker("old issue", open=False)
    assert platform.gate()["status"] == "READY"


def test_stale_evidence_does_not_count(platform):
    old = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    _pass_all(platform, timestamp=old)
    gate = platform.gate()
    assert gate["status"] == "NOT READY"
    assert gate["coverage"] == 0.0


def test_partial_coverage_is_insufficient_data(platform):
    platform.record_evidence(153, "merged", "pass", source="main")
    assert platform.gate()["reason"] == "insufficient data"


def test_unknown_checklist_item_rejected(platform):
    assert "error" in platform.record_evidence(153, "vibes", "pass")


def test_unknown_status_rejected(platform):
    assert "error" in platform.record_evidence(153, "merged", "maybe")


def test_rollout_plan_declared_and_non_executing(platform):
    plan = platform.rollout_plan()
    assert plan["executes_anything"] is False
    assert plan["rollback"]["requires_human_approval"] is True
    assert plan["rollback"]["triggers"]["error_rate"] == "insufficient data"
    plan2 = platform.rollout_plan({"error_rate": 0.05})
    assert plan2["rollback"]["triggers"]["error_rate"] == 0.05


def test_release_notes_honest_without_evidence(platform):
    notes = platform.release_notes()
    assert "NOT READY" in notes
    assert "not yet evidenced" in notes


def test_release_notes_ready(platform):
    _pass_all(platform)
    assert "**READY**" in platform.release_notes()


def test_dashboard_counts(platform):
    dash = platform.dashboard()
    assert dash["modules_total"] == len(catalog())
    assert dash["modules_passing"] == 0
    assert dash["cost"] == 0.0


def test_reports(platform):
    assert platform.report("summary")["status"] == "NOT READY"
    assert "modules" in platform.report("checklist")
    assert "error" in platform.report("nope")


def test_config_from_env():
    cfg = ReleaseConfig.from_env({"LLM_RELEASE_VERSION": "1.32.1",
                                  "LLM_RELEASE_MIN_COVERAGE": "0.9"})
    assert cfg.version == "1.32.1"
    assert cfg.min_coverage == 0.9
    assert cfg.to_dict()["cost"] == 0.0
