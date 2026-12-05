"""Structured deployment events (provider-neutral notifications).

V1.32 — Cloud & Deployment (ADR-019-003, issue #154).

Deployments must be observable: every deployment and rollback emits a
structured event (deployment started/completed/failed, rollback
started/completed, promotion recorded) with the environment, the
artifact tag and a timestamp. There is no chat/Slack/email integration
here — that needs a provider and credentials (out of scope). The
events go to the ``llm.deployment`` logger as one JSON object per
line, which is exactly what a log shipper (issue #159) consumes; the
CI workflow also prints them in the job summary.

Design rules:

- The event dict is built first and returned, so tests assert on the
  dict without touching logging.
- No secret ever enters an event: only the artifact tag (a commit
  SHA), never keys or tokens.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

DEPLOYMENT_LOGGER_NAME = "llm.deployment"

EVENT_DEPLOYMENT_STARTED = "deployment_started"
EVENT_DEPLOYMENT_COMPLETED = "deployment_completed"
EVENT_DEPLOYMENT_FAILED = "deployment_failed"
EVENT_ROLLBACK_STARTED = "rollback_started"
EVENT_ROLLBACK_COMPLETED = "rollback_completed"
EVENT_PROMOTION_RECORDED = "promotion_recorded"

DEPLOYMENT_EVENTS = (
    EVENT_DEPLOYMENT_STARTED,
    EVENT_DEPLOYMENT_COMPLETED,
    EVENT_DEPLOYMENT_FAILED,
    EVENT_ROLLBACK_STARTED,
    EVENT_ROLLBACK_COMPLETED,
    EVENT_PROMOTION_RECORDED,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def emit_deployment_event(
    event: str,
    environment: str,
    artifact_tag: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build and log one structured deployment event.

    Returns the event dict (JSON-serializable) so callers and tests
    can use it directly. Raises :class:`ValueError` on an unknown
    event name.
    """
    if event not in DEPLOYMENT_EVENTS:
        raise ValueError(f"unknown deployment event {event!r}")
    payload: dict[str, Any] = {
        "event": event,
        "environment": environment,
        "artifact_tag": artifact_tag,
        "timestamp": _now_iso(),
        "details": dict(details or {}),
    }
    logging.getLogger(DEPLOYMENT_LOGGER_NAME).info(json.dumps(payload))
    return payload
