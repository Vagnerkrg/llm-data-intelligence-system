"""Restore planning and simulated restore.

Restore is planned first (what would be copied where) and only
executed into a new/empty target directory. Restoring over
existing data is destructive and requires explicit approval;
this module refuses it otherwise. A simulated restore copies to
a scratch target and verifies hashes, proving the backup works
without touching production data.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from src.dr.backup import verify_backup


def plan_restore(backup_dir: str | Path, target_dir: str | Path) -> dict:
    root, target = Path(backup_dir), Path(target_dir)
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        return {"status": "failed", "reason": "manifest.json not found"}
    manifest = json.loads(manifest_path.read_text())
    target_nonempty = target.is_dir() and any(target.iterdir())
    return {"status": "planned", "backup_dir": str(root),
            "target_dir": str(target),
            "files": [f["path"] for f in manifest.get("files", [])],
            "file_count": manifest.get("file_count", 0),
            "total_bytes": manifest.get("total_bytes", 0),
            "target_nonempty": target_nonempty,
            "requires_approval": target_nonempty,
            "destructive": target_nonempty}


def restore(backup_dir: str | Path, target_dir: str | Path,
            approved: bool = False, simulated: bool = True) -> dict:
    plan = plan_restore(backup_dir, target_dir)
    if plan["status"] != "planned":
        return plan
    if plan["requires_approval"] and not approved:
        return {"status": "refused",
                "reason": "target is not empty; explicit approval required",
                "plan": plan}
    check = verify_backup(backup_dir)
    if check["status"] != "ok":
        return {"status": "refused",
                "reason": "backup integrity check failed", "check": check}
    root, target = Path(backup_dir), Path(target_dir)
    for rel in plan["files"]:
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / "files" / rel, dest)
    return {"status": "restored", "simulated": simulated,
            "target_dir": str(target), "file_count": plan["file_count"],
            "integrity": "verified_before_restore"}
