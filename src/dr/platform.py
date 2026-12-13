"""Disaster recovery facade: backup, verify, restore, drills."""
from __future__ import annotations

import time
from pathlib import Path

from src.dr.backup import create_backup, verify_backup
from src.dr.config import SCENARIOS, DisasterRecoveryConfig
from src.dr.metrics import compute_metrics
from src.dr.restore import plan_restore, restore
from src.dr.store import DisasterRecoveryStore


class DisasterRecoveryPlatform:
    def __init__(self, config: DisasterRecoveryConfig | None = None):
        self.config = config or DisasterRecoveryConfig.from_env()
        self.store = DisasterRecoveryStore(self.config.data_dir)

    def backup(self, source_dir: str, label: str = "") -> dict:
        result = create_backup(source_dir, self.config.backup_dir, label)
        ok = result["status"] == "created"
        self.store.record("backup", {
            "result": "success" if ok else "failure",
            "source": source_dir, "label": label,
            "backup_dir": result.get("backup_dir"),
            "created_at": (result.get("manifest") or {}).get("created_at"),
            "file_count": (result.get("manifest") or {}).get("file_count")})
        return result

    def verify(self, backup_dir: str) -> dict:
        result = verify_backup(backup_dir)
        self.store.record("verify", {
            "result": "success" if result["status"] == "ok" else "failure",
            "backup_dir": backup_dir})
        return result

    def plan_restore(self, backup_dir: str, target_dir: str) -> dict:
        return plan_restore(backup_dir, target_dir)

    def restore(self, backup_dir: str, target_dir: str,
                approved: bool = False, simulated: bool = True) -> dict:
        result = restore(backup_dir, target_dir, approved, simulated)
        self.store.record("restore", {
            "result": "success" if result["status"] == "restored" else "failure",
            "backup_dir": backup_dir, "target_dir": target_dir,
            "simulated": simulated, "approved": approved,
            "status": result["status"]})
        return result

    def drill(self, scenario: str, backup_dir: str, scratch_dir: str) -> dict:
        """Game day: simulated restore proving a backup, timed."""
        if scenario not in SCENARIOS:
            return {"status": "failed", "reason": f"unknown scenario: {scenario}",
                    "scenarios": list(SCENARIOS)}
        start = time.monotonic()
        result = restore(backup_dir, scratch_dir, approved=False, simulated=True)
        duration = round(time.monotonic() - start, 3)
        ok = result["status"] == "restored"
        event = self.store.record("drill", {
            "scenario": scenario,
            "result": "success" if ok else "failure",
            "duration_seconds": duration, "backup_dir": backup_dir})
        return {"status": "completed" if ok else "failed",
                "scenario": scenario, "duration_seconds": duration,
                "restore": result, "event": event}

    def metrics(self) -> dict:
        return compute_metrics(self.store.events(),
                               self.config.rpo_target_hours,
                               self.config.rto_target_hours)

    def dashboard(self) -> dict:
        m = self.metrics()
        return {"environment": self.config.environment,
                "backup_status": m["backup_success"],
                "last_successful_backup": m["rpo"].get("last_successful_backup"),
                "backup_age_hours": m["rpo"].get("backup_age_hours"),
                "restore_status": m["restore_success"],
                "rpo": m["rpo"], "rto": m["rto"],
                "scenarios": list(SCENARIOS), "cost": 0.0}
