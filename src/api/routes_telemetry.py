"""Telemetry policy API routes (issue #135).

Reads accept the read-only key; assessments require the execute
scope. Declared policy model only: no collector, no export.
Integration pending: register router in app.py and add
get_telemetry_platform to src/api/dependencies.py.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_telemetry_platform
from src.api.rate_limit import check_rate_limit
from src.telemetry.platform import TelemetryPlatform
from src.telemetry.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class AssessRequest(BaseModel):
    signals: list[dict] | None = None
    pipeline: dict | None = None


@router.get("/api/v1/telemetry/dashboard", dependencies=_READ)
def dashboard(platform: TelemetryPlatform =
              Depends(get_telemetry_platform)):
    return platform.dashboard()


@router.get("/api/v1/telemetry/report", dependencies=_READ)
def report(kind: str = "summary",
           platform: TelemetryPlatform = Depends(get_telemetry_platform)):
    return build_report(kind, platform.assess())


@router.post("/api/v1/telemetry/assess", dependencies=_WRITE)
def assess(body: AssessRequest,
           platform: TelemetryPlatform = Depends(get_telemetry_platform)):
    return platform.assess(body.signals, body.pipeline)
