"""AuditTrailService + declared baseline gate (issue #97).

Service records sanitized events; audit failures are safe: record()
never raises into the caller by default (returns None + counts failure),
so auditing cannot break the audited operation -- failures are visible
in summary(), never silent. Declared baseline: retention + access
control + capabilities, fail-closed; empty = "insufficient data".
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from .config import AuditTrailConfig
from .core import (AuditAction, AuditActor, AuditContext, AuditEvent,
                   AuditEventType, AuditOutcome, AuditResource,
                   AuditSeverity, sanitize_metadata)
from .store import AuditRepository

CAPABILITIES = (
    "structured_events", "independent_from_operational_logging",
    "actor_association", "execution_correlation",
    "correlation_id_association", "security_context_association",
    "authentication_events", "authorization_events",
    "access_denied_events", "api_access_events", "execution_events",
    "tool_governance_events", "cognitive_governance_events",
    "evolution_governance_events", "configuration_change_events",
    "policy_decision_events", "privileged_operation_events",
    "failure_events", "sanitization", "tamper_evidence",
    "retention_policy", "access_control", "sensitive_data_minimized",
    "observability_integration", "execution_trace_integration",
    "security_event_integration", "query_by_execution", "query_by_actor",
    "query_by_resource", "query_by_action", "query_by_period",
    "safe_failure_handling",
)
DISCLAIMER = ("ready means the declared baseline was reviewed and the "
              "hash chain verifies; it does not prove every relevant "
              "action in runtime is audited.")


class AuditTrailService:
    def __init__(self, config: AuditTrailConfig | None = None,
                 repository: AuditRepository | None = None):
        self.config = config or AuditTrailConfig()
        self.repository = repository or AuditRepository(
            self.config.store_path)
        self._failures = 0
        self._declaration: dict | None = None
        declaration_path = self.config.store_path + ".declaration.json"
        if os.path.exists(declaration_path):
            with open(declaration_path, encoding="utf-8") as handle:
                self._declaration = json.load(handle)

    # -- recording -----------------------------------------------------
    def record(self, event_type, action, resource_type, outcome, *,
               resource_id=None, principal_id=None, actor_type="principal",
               execution_id=None, correlation_id=None,
               security_context=None, severity="info", metadata=None,
               raise_on_failure: bool = False) -> AuditEvent | None:
        try:
            event = AuditEvent(
                event_type=AuditEventType(event_type),
                action=AuditAction(action),
                resource=AuditResource(resource_type, resource_id),
                outcome=AuditOutcome(outcome),
                actor=AuditActor(principal_id, actor_type),
                context=AuditContext(execution_id, correlation_id,
                                     security_context or {}),
                severity=AuditSeverity(severity),
                metadata=sanitize_metadata(metadata),
            )
            return self.repository.append(event)
        except Exception:
            self._failures += 1
            if raise_on_failure:
                raise
            return None

    def query(self, **filters) -> list[dict]:
        return [event.to_dict()
                for event in self.repository.query(**filters)]

    def verify_chain(self) -> dict:
        return self.repository.verify_chain()

    # -- declared baseline ---------------------------------------------
    def declare(self, payload: dict) -> dict:
        record = {
            "declared_by": payload.get("declared_by"),
            "approved_by": payload.get("approved_by"),
            "declared_at": payload.get("declared_at"),
            "capabilities": list(payload.get("capabilities") or []),
            "retention_days": payload.get("retention_days"),
            "access_control": payload.get("access_control"),
        }
        path = self.config.store_path + ".declaration.json"
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False)
        self._declaration = record
        return record

    def gate(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        declaration = self._declaration
        if not declaration or not declaration.get("capabilities"):
            return {"status": "insufficient data", "ready": False,
                    "blockers": ["no declaration"], "disclaimer": DISCLAIMER}
        blockers = [f"capability not declared: {c}" for c in CAPABILITIES
                    if c not in declaration["capabilities"]]
        retention = declaration.get("retention_days")
        if not isinstance(retention, int) or retention <= 0:
            blockers.append("retention_days must be a positive int")
        access = declaration.get("access_control") or {}
        if access.get("read_scope") != "admin" or not access.get("owner"):
            blockers.append("access control requires admin read + owner")
        declared_by = declaration.get("declared_by")
        approved_by = declaration.get("approved_by")
        if not declared_by or not approved_by or declared_by == approved_by:
            blockers.append("independent approval required")
        declared_at = declaration.get("declared_at")
        if not declared_at:
            blockers.append("declared_at required")
        elif (now - _parse(declared_at)).days > \
                self.config.declaration_max_age_days:
            blockers.append("declaration stale")
        chain = self.verify_chain()
        if not chain["valid"]:
            blockers.append("hash chain broken")
        return {"status": "ready" if not blockers else "blocked",
                "ready": not blockers, "blockers": blockers,
                "disclaimer": DISCLAIMER}

    def summary(self) -> dict:
        events = self.repository.load()
        by_type: dict[str, int] = {}
        for event in events:
            by_type[event.event_type.value] = \
                by_type.get(event.event_type.value, 0) + 1
        return {"events": len(events), "by_type": by_type,
                "record_failures": self._failures,
                "retention_days": self.config.retention_days,
                "chain": self.verify_chain(), "gate": self.gate()}


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed
