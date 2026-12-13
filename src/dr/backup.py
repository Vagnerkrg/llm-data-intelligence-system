"""Local backup creation and integrity verification.

A backup is a directory with copied files plus a manifest.json
listing every file with its SHA-256 and size. Secret-looking files
are excluded and recorded as excluded, never copied. Verification
recomputes hashes; any mismatch or missing file fails the check.
Nothing here deletes or overwrites source data.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from src.dr.config import SECRET_NAME_PATTERNS


def _is_secret(name: str) -> bool:
    low = name.lower()
    return any(p in low for p in SECRET_NAME_PATTERNS)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(source_dir: str | Path, backup_root: str | Path,
                  label: str = "") -> dict:
    src, root = Path(source_dir), Path(backup_root)
    if not src.is_dir():
        return {"status": "failed", "reason": f"source not found: {src}"}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = root / f"backup-{stamp}" / "files"
    dest.mkdir(parents=True, exist_ok=False)
    files, excluded = [], []
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = path.relative_to(src)
        if _is_secret(path.name):
            excluded.append(str(rel))
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        files.append({"path": str(rel), "sha256": _sha256(target),
                      "size": target.stat().st_size})
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(),
                "label": label, "source": str(src), "files": files,
                "excluded_secrets": excluded,
                "file_count": len(files),
                "total_bytes": sum(f["size"] for f in files)}
    (dest.parent / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False))
    return {"status": "created", "backup_dir": str(dest.parent),
            "manifest": manifest}


def verify_backup(backup_dir: str | Path) -> dict:
    root = Path(backup_dir)
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        return {"status": "failed", "reason": "manifest.json not found",
                "backup_dir": str(root)}
    manifest = json.loads(manifest_path.read_text())
    problems = []
    for entry in manifest.get("files", []):
        path = root / "files" / entry["path"]
        if not path.is_file():
            problems.append({"path": entry["path"], "problem": "missing"})
        elif _sha256(path) != entry["sha256"]:
            problems.append({"path": entry["path"], "problem": "hash_mismatch"})
    return {"status": "ok" if not problems else "failed",
            "backup_dir": str(root),
            "checked": len(manifest.get("files", [])),
            "problems": problems,
            "created_at": manifest.get("created_at")}
