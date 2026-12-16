"""Security test suite API (issue #99). Reads: read key; mutations:
execute. The gate only records declared evidence; it never runs tests."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_security_suite_platform
from src.api.rate_limit import check_rate_limit
from src.security_suite.platform import SecuritySuitePlatform
from src.security_suite.reports import catalog_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/security-suite/summary", dependencies=_READ)
def summary(platform: SecuritySuitePlatform = Depends(
        get_security_suite_platform)):
    return summary_report(platform)


@router.get("/api/v1/security-suite/catalog", dependencies=_READ)
def catalog():
    return catalog_report()


@router.post("/api/v1/security-suite/declarations", dependencies=_WRITE)
def declare(body: Payload,
            platform: SecuritySuitePlatform = Depends(
                get_security_suite_platform)):
    return {"gate": platform.declare(body.payload or {})}
