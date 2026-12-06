"""Observability API routes.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

Read endpoints require any valid API key (the read-only key is
enough: observing the platform never triggers executions). Changes
(suppress, acknowledge) require the full-access key. ``GET /ready``
is public by design, like ``GET /health``: Kubernetes probes
cannot present an API key.

Every access to a dashboard, SLO, alert or cost report emits one
observability audit event (``llm.observability_audit``) with the
key identity — never key material.

The endpoints read from the process-wide ``ObservabilityPlatform``
singleton. Known boundary: executions triggered through
``POST /api/v1/ask`` do not record into the platform yet (see the
ADR); the reports state their sample count, so an empty platform
reads as "no data", never as invented data.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from src.api.auth import ApiKey, require_execute_scope, verify_api_key
from src.api.dependencies import get_observability_platform
from src.api.rate_limit import check_rate_limit
from src.observability.services.audit import (
    EVENT_ALERT_ACKNOWLEDGED,
    EVENT_ALERT_SUPPRESSED,
    EVENT_ALERTS_ACCESS,
    EVENT_COST_ACCESS,
    EVENT_DASHBOARD_ACCESS,
    EVENT_SLOS_ACCESS,
    log_observability_event,
)
from src.observability.services.dashboards import (
    get_dashboard,
    list_dashboards,
)
from src.observability.services.platform import ObservabilityPlatform
from src.observability.services.prometheus import render_prometheus_text

router = APIRouter()


class SuppressRequest(BaseModel):
    """Body for suppressing one alert rule."""

    minutes: int = Field(gt=0, le=1440)


class AcknowledgeRequest(BaseModel):
    """Body for acknowledging one firing alert."""

    fingerprint: str = Field(min_length=1)


def _alert_dict(alert) -> dict:
    """Serialize one alert for the API."""
    return {
        "rule_key": alert.rule_key,
        "fingerprint": alert.fingerprint,
        "severity": alert.severity.value,
        "state": alert.state,
        "started_at": alert.started_at.isoformat(),
        "last_seen": alert.last_seen.isoformat(),
        "last_value": alert.last_value,
        "labels": alert.labels,
        "acknowledged": alert.acknowledged,
    }


@router.get(
    "/metrics",
    response_class=PlainTextResponse,
    dependencies=[
        Depends(verify_api_key),
        Depends(check_rate_limit),
    ],
)
def prometheus_metrics(
    platform: ObservabilityPlatform = Depends(
        get_observability_platform,
    ),
) -> str:
    """Expose platform metrics in Prometheus text format."""
    samples = platform.execution_samples()
    successful = sum(1 for sample in samples if sample.success)
    failed = len(samples) - successful
    return render_prometheus_text(
        executions_successful=successful,
        executions_failed=failed,
        durations_seconds=[sample.duration_ms / 1000.0 for sample in samples],
    )


@router.get("/ready")
def readiness(
    platform: ObservabilityPlatform = Depends(
        get_observability_platform,
    ),
) -> dict:
    """Return dependency readiness (public, like /health)."""
    return platform.readiness()


@router.get(
    "/api/v1/observability/slos",
    dependencies=[
        Depends(verify_api_key),
        Depends(check_rate_limit),
    ],
)
def slo_report(
    api_key: ApiKey = Depends(verify_api_key),
    platform: ObservabilityPlatform = Depends(
        get_observability_platform,
    ),
) -> dict:
    """Return the SLO report with SLIs and error budgets."""
    log_observability_event(
        event=EVENT_SLOS_ACCESS,
        outcome="allowed",
        actor=api_key.key_id,
        resource="slos",
    )
    return {
        "samples": platform.sample_count(),
        "slos": [
            {
                "slo_key": report.slo_key,
                "slo_name": report.slo_name,
                "samples": report.samples,
                "sli": report.sli,
                "target": report.target,
                "met": report.met,
                "error_budget_total": report.error_budget_total,
                "error_budget_consumed": report.error_budget_consumed,
                "error_budget_remaining": report.error_budget_remaining,
                "burn_rate": report.burn_rate,
            }
            for report in platform.slo_report()
        ],
    }


@router.get(
    "/api/v1/observability/alerts",
    dependencies=[
        Depends(verify_api_key),
        Depends(check_rate_limit),
    ],
)
def list_alerts(
    api_key: ApiKey = Depends(verify_api_key),
    platform: ObservabilityPlatform = Depends(
        get_observability_platform,
    ),
) -> dict:
    """Return firing alerts, incidents and suppressions."""
    log_observability_event(
        event=EVENT_ALERTS_ACCESS,
        outcome="allowed",
        actor=api_key.key_id,
        resource="alerts",
    )
    firing = platform.evaluate_alerts()
    incidents = platform.alert_manager.correlate(firing)
    return {
        "firing": [_alert_dict(alert) for alert in firing],
        "incidents": [
            {
                "key": incident.key,
                "rule_keys": incident.rule_keys,
                "severity": incident.severity.value,
                "started_at": incident.started_at.isoformat(),
                "alert_count": incident.alert_count,
            }
            for incident in incidents
        ],
        "suppressions": {
            key: until.isoformat()
            for key, until in platform.alert_manager.suppressions().items()
        },
    }


@router.post(
    "/api/v1/observability/alerts/{rule_key}/suppress",
    dependencies=[
        Depends(require_execute_scope),
        Depends(check_rate_limit),
    ],
)
def suppress_alert(
    rule_key: str,
    body: SuppressRequest,
    api_key: ApiKey = Depends(verify_api_key),
    platform: ObservabilityPlatform = Depends(
        get_observability_platform,
    ),
) -> dict:
    """Suppress one alert rule for a number of minutes."""
    try:
        until = platform.alert_manager.suppress(
            rule_key,
            body.minutes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    log_observability_event(
        event=EVENT_ALERT_SUPPRESSED,
        outcome="allowed",
        actor=api_key.key_id,
        resource=rule_key,
        details={"minutes": body.minutes},
    )
    return {"rule_key": rule_key, "suppressed_until": until.isoformat()}


@router.post(
    "/api/v1/observability/alerts/{rule_key}/acknowledge",
    dependencies=[
        Depends(require_execute_scope),
        Depends(check_rate_limit),
    ],
)
def acknowledge_alert(
    rule_key: str,
    body: AcknowledgeRequest,
    api_key: ApiKey = Depends(verify_api_key),
    platform: ObservabilityPlatform = Depends(
        get_observability_platform,
    ),
) -> dict:
    """Acknowledge one firing alert by fingerprint."""
    acknowledged = platform.alert_manager.acknowledge(body.fingerprint)
    if not acknowledged:
        raise HTTPException(
            status_code=404,
            detail=f"no firing alert {body.fingerprint!r}.",
        )
    log_observability_event(
        event=EVENT_ALERT_ACKNOWLEDGED,
        outcome="allowed",
        actor=api_key.key_id,
        resource=rule_key,
        details={"fingerprint": body.fingerprint},
    )
    return {"rule_key": rule_key, "fingerprint": body.fingerprint}


@router.get(
    "/api/v1/observability/dashboards",
    dependencies=[
        Depends(verify_api_key),
        Depends(check_rate_limit),
    ],
)
def list_dashboards_endpoint(
    api_key: ApiKey = Depends(verify_api_key),
) -> dict:
    """Return the dashboard catalog."""
    log_observability_event(
        event=EVENT_DASHBOARD_ACCESS,
        outcome="allowed",
        actor=api_key.key_id,
        resource="dashboards",
    )
    return {
        "dashboards": [
            dashboard.to_dict() for dashboard in list_dashboards()
        ]
    }


@router.get(
    "/api/v1/observability/dashboards/{key}",
    dependencies=[
        Depends(verify_api_key),
        Depends(check_rate_limit),
    ],
)
def get_dashboard_endpoint(
    key: str,
    api_key: ApiKey = Depends(verify_api_key),
    format: str = Query(default="json"),
) -> dict:
    """Return one dashboard, optionally as Grafana JSON."""
    try:
        dashboard = get_dashboard(key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    log_observability_event(
        event=EVENT_DASHBOARD_ACCESS,
        outcome="allowed",
        actor=api_key.key_id,
        resource=f"dashboards/{key}",
    )
    if format == "grafana":
        return dashboard.to_grafana_json()
    if format != "json":
        raise HTTPException(
            status_code=400,
            detail="format must be 'json' or 'grafana'.",
        )
    return dashboard.to_dict()


@router.get(
    "/api/v1/observability/cost",
    dependencies=[
        Depends(verify_api_key),
        Depends(check_rate_limit),
    ],
)
def cost_report(
    api_key: ApiKey = Depends(verify_api_key),
    platform: ObservabilityPlatform = Depends(
        get_observability_platform,
    ),
) -> dict:
    """Return the monitoring cost report."""
    log_observability_event(
        event=EVENT_COST_ACCESS,
        outcome="allowed",
        actor=api_key.key_id,
        resource="cost",
    )
    return platform.cost_report()
