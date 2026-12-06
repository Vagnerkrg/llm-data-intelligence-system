"""Observability audit logging.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

One structured audit event per observability access or change,
emitted through the project's ``StructuredLogger`` (JSON lines)
on the ``llm.observability_audit`` logger. It covers what issue
#159 requires: dashboard access, alert changes, configuration
changes, log access and trace access.

An event never contains secret material: details are redacted
with the same contract as the runtime config before they are
logged. The function returns the logged context dict, so callers
and tests can assert on it without touching logging.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from src.config.runtime import redact_mapping
from src.logging.structured_logger import StructuredLogger

OBSERVABILITY_AUDIT_LOGGER_NAME = "llm.observability_audit"

EVENT_DASHBOARD_ACCESS = "observability.dashboard.access"
EVENT_ALERTS_ACCESS = "observability.alerts.access"
EVENT_ALERT_SUPPRESSED = "observability.alert.suppressed"
EVENT_ALERT_ACKNOWLEDGED = "observability.alert.acknowledged"
EVENT_CONFIG_CHANGED = "observability.config.changed"
EVENT_LOGS_ACCESS = "observability.logs.access"
EVENT_TRACES_ACCESS = "observability.traces.access"
EVENT_SLOS_ACCESS = "observability.slos.access"
EVENT_COST_ACCESS = "observability.cost.access"

OBSERVABILITY_AUDIT_EVENTS = (
    EVENT_DASHBOARD_ACCESS,
    EVENT_ALERTS_ACCESS,
    EVENT_ALERT_SUPPRESSED,
    EVENT_ALERT_ACKNOWLEDGED,
    EVENT_CONFIG_CHANGED,
    EVENT_LOGS_ACCESS,
    EVENT_TRACES_ACCESS,
    EVENT_SLOS_ACCESS,
    EVENT_COST_ACCESS,
)

_audit_logger = StructuredLogger(OBSERVABILITY_AUDIT_LOGGER_NAME)


def log_observability_event(
    *,
    event: str,
    outcome: str,
    actor: Optional[str] = None,
    resource: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Emit one structured observability audit event.

    ``outcome`` is "allowed" or "denied". ``actor`` is the key
    identity ("full" / "readonly"), never key material. Details
    are redacted before logging.
    """
    if event not in OBSERVABILITY_AUDIT_EVENTS:
        raise ValueError(f"unknown observability audit event {event!r}.")
    if outcome not in ("allowed", "denied"):
        raise ValueError(f"unknown audit outcome {outcome!r}.")

    context: Dict[str, Any] = {
        "event": event,
        "outcome": outcome,
    }
    if actor is not None:
        context["actor"] = actor
    if resource is not None:
        context["resource"] = resource
    if details:
        context["details"] = redact_mapping(details)

    _audit_logger.info(event, context)
    return context
