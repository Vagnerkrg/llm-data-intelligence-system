"""Tests for disaster recovery, backup & BC validation (#152)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.dr.backup import create_backup, verify_backup
from src.dr.config import DisasterRecoveryConfig
from src.dr.metrics import compute_metrics
from src.dr.platform import DisasterRecoveryPlatform
from src.dr.restore import plan_restore, restore


def _source(tmp_path: Path) -> Path:
    src = tmp_path / "data"
    (src / "sub").mkdir(parents=True)
    (src / "a.txt").write_text("alpha")
    (src / "sub" / "b.json").write_text('{"k": 1}')
    (src / ".env").write_text("SECRET=never-backup-me")
    return src


def _platform(tmp_path: Path) -> DisasterRecoveryPlatform:
    return DisasterRecoveryPlatform(DisasterRecoveryConfig(
        data_dir=str(tmp_path / "dr"), backup_dir=str(tmp_path / "backups"),
        rpo_target_hours=24.0, rto_target_hours=4.0))


def test_backup_copies_files_and_excludes_secrets(tmp_path):
    result = create_backup(_source(tmp_path), tmp_path / "backups")
    assert result["status"] == "created"
    manifest = result["manifest"]
    assert manifest["file_count"] == 2
    assert manifest["excluded_secrets"] == [".env"]
    assert not (Path(result["backup_dir"]) / "files" / ".env").exists()


def test_verify_ok_then_detects_corruption(tmp_path):
    result = create_backup(_source(tmp_path), tmp_path / "backups")
    assert verify_backup(result["backup_dir"])["status"] == "ok"
    victim = Path(result["backup_dir"]) / "files" / "a.txt"
    victim.write_text("tampered")
    check = verify_backup(result["backup_dir"])
    assert check["status"] == "failed"
    assert check["problems"][0]["problem"] == "hash_mismatch"


def test_verify_missing_manifest(tmp_path):
    assert verify_backup(tmp_path)["status"] == "failed"


def test_restore_into_empty_target(tmp_path):
    result = create_backup(_source(tmp_path), tmp_path / "backups")
    out = restore(result["backup_dir"], tmp_path / "restored")
    assert out["status"] == "restored" and out["simulated"] is True
    assert (tmp_path / "restored" / "a.txt").read_text() == "alpha"


def test_restore_over_existing_data_refused_without_approval(tmp_path):
    result = create_backup(_source(tmp_path), tmp_path / "backups")
    target = tmp_path / "live"
    target.mkdir()
    (target / "keep.txt").write_text("do not overwrite")
    plan = plan_restore(result["backup_dir"], target)
    assert plan["requires_approval"] is True and plan["destructive"] is True
    out = restore(result["backup_dir"], target)
    assert out["status"] == "refused"
    assert (target / "keep.txt").read_text() == "do not overwrite"


def test_restore_refuses_corrupt_backup(tmp_path):
    result = create_backup(_source(tmp_path), tmp_path / "backups")
    (Path(result["backup_dir"]) / "files" / "a.txt").write_text("bad")
    out = restore(result["backup_dir"], tmp_path / "restored", approved=True)
    assert out["status"] == "refused"


def test_metrics_insufficient_data_without_events():
    m = compute_metrics([], rpo_target_hours=24.0, rto_target_hours=4.0)
    assert m["backup_success"]["status"] == "insufficient data"
    assert m["rpo"]["status"] == "insufficient data"
    assert m["rto"]["status"] == "insufficient data"


def test_metrics_rpo_measured_against_declared_target():
    created = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
    events = [{"kind": "backup", "result": "success", "created_at": created}]
    m = compute_metrics(events, rpo_target_hours=24.0)
    assert m["rpo"]["status"] == "measured"
    assert m["rpo"]["within_target"] is False
    assert m["backup_success"]["rate"] == 1.0


def test_metrics_rto_from_measured_drill_only():
    events = [{"kind": "drill", "result": "success", "duration_seconds": 3600}]
    m = compute_metrics(events, rto_target_hours=4.0)
    assert m["rto"]["measured_hours"] == 1.0
    assert m["rto"]["within_target"] is True


def test_platform_backup_drill_dashboard_flow(tmp_path):
    platform = _platform(tmp_path)
    backup = platform.backup(str(_source(tmp_path)), label="test")
    assert backup["status"] == "created"
    drill = platform.drill("data_corruption", backup["backup_dir"],
                           str(tmp_path / "scratch"))
    assert drill["status"] == "completed"
    dash = platform.dashboard()
    assert dash["backup_age_hours"] is not None
    assert dash["rto"]["status"] == "measured"
    assert dash["cost"] == 0.0


def test_platform_unknown_scenario_rejected(tmp_path):
    platform = _platform(tmp_path)
    out = platform.drill("alien_invasion", "x", "y")
    assert out["status"] == "failed"


def test_config_targets_unset_by_default():
    cfg = DisasterRecoveryConfig.from_env({})
    assert cfg.rpo_target_hours is None and cfg.rto_target_hours is None
    assert cfg.to_dict()["cost"] == 0.0


def test_manifest_hashes_match_files(tmp_path):
    result = create_backup(_source(tmp_path), tmp_path / "backups")
    manifest = json.loads(
        (Path(result["backup_dir"]) / "manifest.json").read_text())
    assert all(len(f["sha256"]) == 64 for f in manifest["files"])
