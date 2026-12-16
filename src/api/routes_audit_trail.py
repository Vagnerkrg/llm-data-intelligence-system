"""Audit-trail API (issue #97). Reads: read key; mutations: execute.
Wired in app.py/dependencies.py. Audit reads use the read key;
admin-scope restriction and real event producers remain gaps."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_audit_trail_service
from src.api.rate_limit import check_rate_limit
from src.audit_trail.platform import AuditTrailService
from src.audit_trail.reports import summary_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class Payload(BaseModel):
    payload: dict | None = None


@router.get("/api/v1/audit-trail/summary", dependencies=_READ)
def summary(service: AuditTrailService = Depends(get_audit_trail_service)):
    return summary_report(service)


@router.get("/api/v1/audit-trail/events", dependencies=_READ)
def events(execution_id: str | None = None, actor: str | None = None,
           resource: str | None = None, action: str | None = None,
           event_type: str | None = None, since: str | None = None,
           until: str | None = None,
           service: AuditTrailService = Depends(get_audit_trail_service)):
    return {"events": service.query(
        execution_id=execution_id, actor=actor, resource=resource,
        action=action, event_type=event_type, since=since, until=until)}


@router.post("/api/v1/audit-trail/declarations", dependencies=_WRITE)
def declare(body: Payload, service: AuditTrailService = Depends(
        get_audit_trail_service)):
    service.declare(body.payload or {})
    return {"gate": service.gate()["status"]}
