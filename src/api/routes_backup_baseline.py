"""Backup Baseline API (issue #128). Reads: read key; mutations: execute.
Integration pending: register router in app.py and add
get_backup_baseline_platform to src/api/dependencies.py.
No route copies, restores or deletes anything."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_backup_baseline_platform
from src.api.rate_limit import check_rate_limit
from src.backup_baseline.platform import BackupBaselinePlatform
from src.backup_baseline.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]

class Payload(BaseModel):
    payload: dict | None = None

@router.get("/api/v1/backup-baseline/dashboard", dependencies=_READ)
def dashboard(platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return platform.dashboard()

@router.get("/api/v1/backup-baseline/evaluate", dependencies=_READ)
def evaluate(platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return platform.evaluate()

@router.post("/api/v1/backup-baseline/classifications", dependencies=_WRITE)
def classify(body: Payload, platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return platform.classify(body.payload or {})

@router.post("/api/v1/backup-baseline/policies", dependencies=_WRITE)
def declare_policy(body: Payload, platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return platform.declare_policy(body.payload or {})

@router.post("/api/v1/backup-baseline/backups", dependencies=_WRITE)
def record_backup(body: Payload, platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return platform.record_backup(body.payload or {})

@router.post("/api/v1/backup-baseline/restore-tests", dependencies=_WRITE)
def record_restore_test(body: Payload, platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return platform.record_restore_test(body.payload or {})

@router.post("/api/v1/backup-baseline/recovery-plan", dependencies=_WRITE)
def declare_recovery_plan(body: Payload, platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return platform.declare_recovery_plan(body.payload or {})

@router.get("/api/v1/backup-baseline/report/{kind}", dependencies=_READ)
def report(kind: str, platform: BackupBaselinePlatform = Depends(get_backup_baseline_platform)):
    return build_report(kind, platform)
