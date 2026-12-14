"""CI/CD gates API (issue #123). Integration pending: register router
in app.py and add get_cicd_gates_platform to dependencies.py.
Inventory/validation of declared gates only; workflows are never
edited and CI is never executed here."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_cicd_gates_platform
from src.api.rate_limit import check_rate_limit
from src.cicd_gates.platform import CicdGatesPlatform
from src.cicd_gates.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/cicd-gates/dashboard", dependencies=_READ)
def dashboard(platform: CicdGatesPlatform = Depends(get_cicd_gates_platform)):
    return platform.dashboard()


@router.get("/api/v1/cicd-gates/report/{kind}", dependencies=_READ)
def report(kind: str,
           platform: CicdGatesPlatform = Depends(get_cicd_gates_platform)):
    return build_report(kind, platform)


@router.post("/api/v1/cicd-gates/validate", dependencies=_WRITE)
def validate(body: Payload,
             platform: CicdGatesPlatform = Depends(get_cicd_gates_platform)):
    return platform.validate(body.payload or {})
