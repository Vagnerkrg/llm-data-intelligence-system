"""Disaster recovery API routes (V1.32 #152).

Reads accept the read-only key. Backup/verify/drill and restore
require the execute scope. Restore over existing data is refused
without explicit approval in the request body.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_dr_platform
from src.api.rate_limit import check_rate_limit
from src.dr.platform import DisasterRecoveryPlatform
from src.dr.reports import REPORT_NAMES, build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class BackupRequest(BaseModel):
    source_dir: str
    label: str = ""


class RestoreRequest(BaseModel):
    backup_dir: str
    target_dir: str
    approved: bool = False
    simulated: bool = True


class DrillRequest(BaseModel):
    scenario: str
    backup_dir: str
    scratch_dir: str


@router.get("/api/v1/dr/dashboard", dependencies=_READ)
def dashboard(platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return platform.dashboard()


@router.get("/api/v1/dr/metrics", dependencies=_READ)
def metrics(platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return platform.metrics()


@router.get("/api/v1/dr/reports/{name}", dependencies=_READ)
def report(name: str,
           platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return build_report(name, platform.dashboard(), platform.store.events())


@router.post("/api/v1/dr/backup", dependencies=_WRITE)
def backup(req: BackupRequest,
           platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return platform.backup(req.source_dir, req.label)


@router.post("/api/v1/dr/verify", dependencies=_WRITE)
def verify(req: RestoreRequest,
           platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return platform.verify(req.backup_dir)


@router.post("/api/v1/dr/restore/plan", dependencies=_WRITE)
def plan(req: RestoreRequest,
         platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return platform.plan_restore(req.backup_dir, req.target_dir)


@router.post("/api/v1/dr/restore", dependencies=_WRITE)
def do_restore(req: RestoreRequest,
               platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return platform.restore(req.backup_dir, req.target_dir,
                            req.approved, req.simulated)


@router.post("/api/v1/dr/drill", dependencies=_WRITE)
def drill(req: DrillRequest,
          platform: DisasterRecoveryPlatform = Depends(get_dr_platform)):
    return platform.drill(req.scenario, req.backup_dir, req.scratch_dir)
