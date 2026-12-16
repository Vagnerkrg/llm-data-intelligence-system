"""Reports for audit trail (issue #97)."""
from __future__ import annotations

from .platform import AuditTrailService


def summary_report(service: AuditTrailService) -> dict:
    return {"report": "audit-trail-summary", **service.summary()}
