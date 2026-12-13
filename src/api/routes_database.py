"""Database API routes (V1.32 #157).

Reads accept the read-only key. Planning/audit require execute scope.
Local model only: no managed service is provisioned, no DDL runs.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_database_platform
from src.api.rate_limit import check_rate_limit
from src.database.platform import DatabasePlatform
from src.database.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class MigrationRequest(BaseModel):
    migration: dict = {}


class AuditRequest(BaseModel):
    kind: str = "access"
    detail: dict = {}


@router.get("/api/v1/database/dashboard", dependencies=_READ)
def dashboard(platform: DatabasePlatform = Depends(get_database_platform)):
    return platform.dashboard()


@router.get("/api/v1/database/reports/{name}", dependencies=_READ)
def report(name: str,
           platform: DatabasePlatform = Depends(get_database_platform)):
    return build_report(platform, name)


@router.post("/api/v1/database/migrations/plan", dependencies=_WRITE)
def migration_plan(
        request: MigrationRequest,
        platform: DatabasePlatform = Depends(get_database_platform)):
    return platform.plan_migration(request.migration)


@router.post("/api/v1/database/audit", dependencies=_WRITE)
def audit(request: AuditRequest,
          platform: DatabasePlatform = Depends(get_database_platform)):
    return platform.audit(request.kind, request.detail)
