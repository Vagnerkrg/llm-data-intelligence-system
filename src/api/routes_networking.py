"""Networking API routes (V1.32 #156).

Reads accept the read-only key. Evaluations require the execute scope.
Everything is a local model: no cloud provisioning, no DNS/firewall
changes, no real traffic is moved.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.auth import require_execute_scope, verify_api_key
from src.api.dependencies import get_networking_platform
from src.api.rate_limit import check_rate_limit
from src.networking.platform import NetworkingPlatform
from src.networking.reports import REPORT_NAMES, build_report

router = APIRouter()
_READ = [Depends(verify_api_key), Depends(check_rate_limit)]
_WRITE = [Depends(require_execute_scope), Depends(check_rate_limit)]


class FlowRequest(BaseModel):
    rules: list[dict] = []
    flow: dict = {}


class BackendsRequest(BaseModel):
    backends: list[dict] = []
    strategy: str = "least-connections"


class CertificatesRequest(BaseModel):
    certificates: list[dict] = []


class AlertsRequest(BaseModel):
    metrics: dict = {}
    thresholds: dict = {}


@router.get("/api/v1/networking/dashboard", dependencies=_READ)
def dashboard(platform: NetworkingPlatform = Depends(get_networking_platform)):
    return platform.dashboard()


@router.get("/api/v1/networking/metrics", dependencies=_READ)
def metrics(platform: NetworkingPlatform = Depends(get_networking_platform)):
    return platform.metrics()


@router.get("/api/v1/networking/reports/{name}", dependencies=_READ)
def report(name: str,
           platform: NetworkingPlatform = Depends(get_networking_platform)):
    return build_report(platform, name)


@router.get("/api/v1/networking/egress/{host}", dependencies=_READ)
def egress(host: str,
           platform: NetworkingPlatform = Depends(get_networking_platform)):
    return platform.egress(host)


@router.post("/api/v1/networking/policy", dependencies=_WRITE)
def policy(body: FlowRequest,
           platform: NetworkingPlatform = Depends(get_networking_platform)):
    return platform.evaluate_flow(body.rules, body.flow)


@router.post("/api/v1/networking/load-balancer", dependencies=_WRITE)
def load_balancer(body: BackendsRequest,
                  platform: NetworkingPlatform = Depends(get_networking_platform)):
    return platform.select_backend(body.backends, body.strategy)


@router.post("/api/v1/networking/tls", dependencies=_WRITE)
def tls(body: CertificatesRequest,
        platform: NetworkingPlatform = Depends(get_networking_platform)):
    return platform.certificates(body.certificates)


@router.post("/api/v1/networking/alerts", dependencies=_WRITE)
def alerts(body: AlertsRequest,
           platform: NetworkingPlatform = Depends(get_networking_platform)):
    return platform.alerts(body.metrics, body.thresholds)
