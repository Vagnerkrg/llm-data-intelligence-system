"""Governance API (issue #98). Reads: read key; mutations: execute.
Wired in app.py/dependencies.py. Agent Runtime, Tool Execution,
Cognitive Learning and Autonomous Evolution still must evaluate before
acting and consume the ALLOW receipt (bypass prevention gap)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_governance_platform
from src.api.rate_limit import check_rate_limit
from src.governance.platform import GovernancePlatform
from src.governance.reports import decisions_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/governance/summary", dependencies=_READ)
def summary(platform: GovernancePlatform = Depends(get_governance_platform)):
    return summary_report(platform)


@router.get("/api/v1/governance/decisions", dependencies=_READ)
def decisions(limit: int = 100,
              platform: GovernancePlatform = Depends(
                  get_governance_platform)):
    return decisions_report(platform, limit=limit)


@router.post("/api/v1/governance/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: GovernancePlatform = Depends(get_governance_platform)):
    return {"gate": platform.declare(body.payload or {})}


@router.post("/api/v1/governance/evaluate", dependencies=_WRITE)
def evaluate(body: Payload,
             platform: GovernancePlatform = Depends(
                 get_governance_platform)):
    return platform.evaluate(body.payload or {})
