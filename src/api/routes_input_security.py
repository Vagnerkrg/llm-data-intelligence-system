"""Input security API (issue #94). Reads: read key; mutations: execute.
Router registered in app.py. The validate route never echoes input."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.rate_limit import check_rate_limit
from src.input_security.config import InputSecurityConfig
from src.input_security.reports import summary_report
from src.input_security.validator import InputSecurityError, validate_value

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | list | str | int | float | bool | None = None


@router.get("/api/v1/input-security/summary", dependencies=_READ)
def summary():
    return summary_report()


@router.post("/api/v1/input-security/validate", dependencies=_WRITE)
def validate(body: Payload):
    try:
        validate_value(body.payload, InputSecurityConfig.from_env())
    except InputSecurityError as exc:
        return {"valid": False, "code": exc.code}
    return {"valid": True}
