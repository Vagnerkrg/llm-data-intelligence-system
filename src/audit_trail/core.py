"""Audit Trail & Governance Events (#97).

Independent from operational logging: structured, correlatable, sanitized,
hash-chained (tamper-evident) audit events. Stdlib only; secrets never
enter an event -- secret-looking metadata fields are dropped by name and
secret-looking values are redacted, never stored.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class AuditEventType(str, Enum):
    AUTHENTICATION_SUCCESS = "authentication_success"
    AUTHENTICATION_FAILURE = "authentication_failure"
    AUTHORIZATION_ALLOWED = "authorization_allowed"
    AUTHORIZATION_DENIED = "authorization_denied"
    PROTECTED_RESOURCE_ACCESS = "protected_resource_access"
    INVALID_ACCESS_ATTEMPT = "invalid_access_attempt"
    EXECUTION_STARTED = "execution_started"
    EXECUTION_COMPLETED = "execution_completed"
    EXECUTION_FAILED = "execution_failed"
    TOOL_EXECUTION_ALLOWED = "tool_execution_allowed"
    TOOL_EXECUTION_DENIED = "tool_execution_denied"
    COGNITIVE_ACTION_ALLOWED = "cognitive_action_allowed"
    COGNITIVE_ACTION_DENIED = "cognitive_action_denied"
    EVOLUTION_ACTION_ALLOWED = "evolution_action_allowed"
    EVOLUTION_ACTION_DENIED = "evolution_action_denied"
    ADAPTATION_APPLIED = "adaptation_applied"
    CONFIGURATION_CHANGED = "configuration_changed"
    PRIVILEGED_OPERATION = "privileged_operation"
    ADMINISTRATIVE_OPERATION = "administrative_operation"
    SECURITY_POLICY_DECISION = "security_policy_decision"
    RELEVANT_FAILURE = "relevant_failure"


class AuditOutcome(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    ALLOWED = "allowed"
    DENIED = "denied"
    ERROR = "error"


class AuditSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    HIGH = "high"
    CRITICAL = "critical"


_SECRET_FIELD = re.compile(
    r"(?i)(secret|password|passwd|token|api[_-]?key|credential|"
    r"authorization|private[_-]?key|cookie)")
_SECRET_VALUE = re.compile(
    r"(?i)(bearer\s+\S{8,}|sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,}|"
    r"AKIA[0-9A-Z]{12,})")
REDACTED = "[REDACTED]"


def sanitize_metadata(metadata: dict | None) -> dict:
    """Drop secret fields by name; redact secret-looking values deeply."""
    if not metadata:
        return {}
    clean = {}
    for key, value in metadata.items():
        if _SECRET_FIELD.search(str(key)):
            continue  # never stored, not even redacted-by-name value
        clean[str(key)] = _sanitize_value(value)
    return clean


def _sanitize_value(value):
    if isinstance(value, dict):
        return sanitize_metadata(value)
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(v) for v in value]
    if isinstance(value, str) and _SECRET_VALUE.search(value):
        return REDACTED
    return value


@dataclass(frozen=True)
class AuditActor:
    principal_id: str | None = None
    actor_type: str = "principal"  # principal | system | anonymous

    def to_dict(self) -> dict:
        return {"principal_id": self.principal_id,
                "actor_type": self.actor_type}


@dataclass(frozen=True)
class AuditResource:
    resource_type: str
    resource_id: str | None = None

    def to_dict(self) -> dict:
        return {"resource_type": self.resource_type,
                "resource_id": self.resource_id}


@dataclass(frozen=True)
class AuditAction:
    name: str

    def to_dict(self) -> dict:
        return {"name": self.name}


@dataclass(frozen=True)
class AuditContext:
    execution_id: str | None = None
    correlation_id: str | None = None
    security_context: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"execution_id": self.execution_id,
                "correlation_id": self.correlation_id,
                "security_context": sanitize_metadata(
                    self.security_context)}


@dataclass(frozen=True)
class AuditEvent:
    event_type: AuditEventType
    action: AuditAction
    resource: AuditResource
    outcome: AuditOutcome
    actor: AuditActor = field(default_factory=AuditActor)
    context: AuditContext = field(default_factory=AuditContext)
    severity: AuditSeverity = AuditSeverity.INFO
    metadata: dict = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: str = field(default_factory=lambda: datetime.now(
        timezone.utc).isoformat())
    previous_hash: str = ""
    event_hash: str = ""

    def payload(self) -> dict:
        """Canonical dict without hash fields (schema of the issue)."""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp,
            "actor": self.actor.to_dict(),
            "action": self.action.name,
            "resource": self.resource.to_dict(),
            "execution_id": self.context.execution_id,
            "correlation_id": self.context.correlation_id,
            "security_context": self.context.to_dict()["security_context"],
            "outcome": self.outcome.value,
            "severity": self.severity.value,
            "metadata": sanitize_metadata(self.metadata),
        }

    def compute_hash(self) -> str:
        canonical = json.dumps(self.payload(), sort_keys=True,
                               ensure_ascii=False)
        return hashlib.sha256(
            (self.previous_hash + canonical).encode()).hexdigest()

    def to_dict(self) -> dict:
        record = self.payload()
        record["previous_hash"] = self.previous_hash
        record["event_hash"] = self.event_hash
        return record

    @classmethod
    def from_dict(cls, record: dict) -> "AuditEvent":
        actor = record.get("actor") or {}
        resource = record.get("resource") or {}
        if isinstance(resource, str):
            resource = {"resource_type": resource}
        return cls(
            event_type=AuditEventType(record["event_type"]),
            action=AuditAction(record["action"]),
            resource=AuditResource(resource.get("resource_type", ""),
                                   resource.get("resource_id")),
            outcome=AuditOutcome(record["outcome"]),
            actor=AuditActor(actor.get("principal_id"),
                             actor.get("actor_type", "principal")),
            context=AuditContext(record.get("execution_id"),
                                 record.get("correlation_id"),
                                 record.get("security_context") or {}),
            severity=AuditSeverity(record.get("severity", "info")),
            metadata=record.get("metadata") or {},
            event_id=record["event_id"],
            timestamp=record["timestamp"],
            previous_hash=record.get("previous_hash", ""),
            event_hash=record.get("event_hash", ""),
        )
