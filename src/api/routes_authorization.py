"""Authorization baseline API (issue #93). Reads: read key; mutations:
execute. Router registered in app.py; platform via
src/api/dependencies.py. Declared baseline only.
No route accepts credential values; decisions use declared policies."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_authorization_platform
from src.api.rate_limit import check_rate_limit
from src.authorization.platform import AuthorizationPlatform
from src.authorization.reports import policies_report, summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/authorization/summary", dependencies=_READ)
def summary(platform: AuthorizationPlatform = Depends(
        get_authorization_platform)):
    return summary_report(platform)


@router.get("/api/v1/authorization/policies", dependencies=_READ)
def policies(platform: AuthorizationPlatform = Depends(
        get_authorization_platform)):
    return policies_report(platform)


@router.post("/api/v1/authorization/policies", dependencies=_WRITE)
def declare_policy(body: Payload, platform: AuthorizationPlatform = Depends(
        get_authorization_platform)):
    policy = platform.declare_policy(body.payload or {})
    return {"policy_id": policy.policy_id, "effect": policy.effect}
