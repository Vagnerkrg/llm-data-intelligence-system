"""Service communication API routes (issue #133).

Reads accept the read-only key; assessments/contracts require the
execute scope. Local declared model only: no sockets, no real DNS.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_service_comm_platform
from src.api.rate_limit import check_rate_limit
from src.service_comm.platform import ServiceCommPlatform
from src.service_comm.reports import build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class AssessRequest(BaseModel):
    services: list[dict] | None = None
    policies: list[dict] | None = None


class ContractRequest(BaseModel):
    consumer: str
    provider: str
    endpoint: str
    requires_version: str | None = None
    method: str | None = None


@router.get("/api/v1/service-comm/dashboard", dependencies=_READ)
def dashboard(platform: ServiceCommPlatform =
              Depends(get_service_comm_platform)):
    return platform.dashboard()


@router.get("/api/v1/service-comm/report", dependencies=_READ)
def report(platform: ServiceCommPlatform =
           Depends(get_service_comm_platform)):
    return build_report("summary", platform.dashboard())


@router.get("/api/v1/service-comm/discover/{name}", dependencies=_READ)
def discover(name: str, requires_version: str | None = None,
             platform: ServiceCommPlatform =
             Depends(get_service_comm_platform)):
    return platform.discover(name, requires_version)


@router.post("/api/v1/service-comm/assess", dependencies=_WRITE)
def assess(body: AssessRequest, platform: ServiceCommPlatform =
           Depends(get_service_comm_platform)):
    return platform.assess(body.services, body.policies)


@router.post("/api/v1/service-comm/contract", dependencies=_WRITE)
def contract(body: ContractRequest, platform: ServiceCommPlatform =
             Depends(get_service_comm_platform)):
    return platform.contract(body.consumer, body.provider, body.endpoint,
                             body.requires_version, body.method)
