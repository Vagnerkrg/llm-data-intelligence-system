"""Data & persistence architecture API routes (issue #134).

Reads accept the read-only key; assessments require the execute
scope. Declared architecture model only: no database connection,
no data movement, no DDL.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_persistence_platform
from src.api.rate_limit import check_rate_limit
from src.persistence.platform import PersistencePlatform
from src.persistence.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class AssessRequest(BaseModel):
    profiles: list[dict] | None = None


class EvolutionRequest(BaseModel):
    old: dict
    new: dict


class IntegrityRequest(BaseModel):
    records: list[dict]


@router.get("/api/v1/persistence/dashboard", dependencies=_READ)
def dashboard(platform: PersistencePlatform =
              Depends(get_persistence_platform)):
    return platform.dashboard()


@router.get("/api/v1/persistence/report", dependencies=_READ)
def report(platform: PersistencePlatform =
           Depends(get_persistence_platform)):
    return build_report("summary", platform.dashboard())


@router.post("/api/v1/persistence/assess", dependencies=_WRITE)
def assess(body: AssessRequest, platform: PersistencePlatform =
           Depends(get_persistence_platform)):
    return platform.assess(body.profiles)


@router.post("/api/v1/persistence/schema-evolution",
             dependencies=_WRITE)
def schema_evolution(body: EvolutionRequest,
                     platform: PersistencePlatform =
                     Depends(get_persistence_platform)):
    return platform.evolution(body.old, body.new)


@router.post("/api/v1/persistence/integrity", dependencies=_WRITE)
def integrity(body: IntegrityRequest, platform: PersistencePlatform =
              Depends(get_persistence_platform)):
    return platform.integrity(body.records)
