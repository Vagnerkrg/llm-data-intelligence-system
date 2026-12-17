"""Declared-evidence gate for the Cognitive Trace Visualization (#107).

Ready only when a fresh, independently approved declaration maps
every required topic to evidence and declares compatibility
validation against issues #103/#106, the V1.28/V1.29 contracts and
the V1.30 security baseline. Empty = "insufficient data". Ready
means the UI delivery is declared complete; it does not prove a
deployed trace view works against a live backend, that polling is
load-safe in production, or that the trace endpoint returns
complete events.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .catalog import (
    ALL_TOPICS, EVENT_CATEGORIES, EXECUTION_STATUSES,
    REQUIRED_TOPICS, TRACE_STAGES, VIEW_STATES,
)
from .config import UiTraceConfig
from .store import JsonlStore, reject_secret_fields

DISCLAIMER = (
    "ready means a fresh approved declaration maps every cognitive "
    "trace topic to evidence and declares "
    "#103/#106/V1.28/V1.29/V1.30 compatibility validation; it does "
    "not prove a deployed trace view works against a live backend "
    "or that the trace endpoint returns complete events")
VALIDATIONS = (
    "validated_issue_103", "validated_issue_106",
    "validated_v1_28_contract", "validated_v1_29_contract",
    "validated_v1_30_security",
)


def _parse(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(
        tzinfo=timezone.utc)


class UiTracePlatform:
    def __init__(self, config: UiTraceConfig | None = None,
                 store: JsonlStore | None = None):
        self.config = config or UiTraceConfig()
        self.store = store or JsonlStore(self.config.store_path)
        declarations = [
            record for record in self.store.records
            if record.get("kind") == "ui_trace_declaration"]
        self._declaration = declarations[-1] if declarations else None

    def declare(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("declaration must be a mapping")
        topics = payload.get("topics") or {}
        reject_secret_fields(
            {key: value for key, value in payload.items()
             if key != "topics"})
        if isinstance(topics, dict):
            reject_secret_fields(list(topics.values()))
        if not isinstance(topics, dict):
            raise ValueError(
                "topics must map topic -> evidence reference")
        unknown = sorted(set(topics) - set(ALL_TOPICS))
        if unknown:
            raise ValueError(f"unknown topics: {unknown}")
        for topic, ref in topics.items():
            if not isinstance(ref, str) or not ref.strip():
                raise ValueError(f"topic {topic} needs an evidence ref")
            if "://" in ref and not ref.startswith("https://"):
                raise ValueError(
                    f"topic {topic} ref must be https or path")
        record = {
            "kind": "ui_trace_declaration",
            "declared_by": payload.get("declared_by"),
            "approved_by": payload.get("approved_by"),
            "declared_at": payload.get("declared_at"),
            "validations": {
                name: payload.get(name) is True
                for name in VALIDATIONS},
            "topics": [
                {"topic": name, "evidence_ref": topics[name]}
                for name in ALL_TOPICS if name in topics],
        }
        reject_secret_fields(record)
        self.store.append(record)
        self._declaration = record
        return self.gate()

    def gate(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        if not self._declaration:
            return {"ready": False, "status": "insufficient data",
                    "blockers": ["no declaration"],
                    "disclaimer": DISCLAIMER, "cost": 0.0}
        declaration = self._declaration
        covered = {
            item["topic"]
            for item in declaration.get("topics", [])}
        blockers = []
        missing = [topic for topic in ALL_TOPICS
                   if topic not in covered]
        if missing:
            blockers.append(f"missing topics: {missing}")
        validations = declaration.get("validations") or {}
        for name in VALIDATIONS:
            if not validations.get(name):
                blockers.append(f"validation not declared: {name}")
        declared_by = declaration.get("declared_by")
        approved_by = declaration.get("approved_by")
        if not declared_by or not approved_by or \
                declared_by == approved_by:
            blockers.append("independent approval required")
        declared_at = _parse(declaration.get("declared_at"))
        if declared_at is None:
            blockers.append("declared_at required")
        elif declared_at > now or now - declared_at > timedelta(
                days=self.config.declaration_max_age_days):
            blockers.append("declaration stale or in the future")
        return {
            "ready": not blockers,
            "status": "ready" if not blockers else "blocked",
            "blockers": blockers,
            "covered": len(covered & set(ALL_TOPICS)),
            "required": len(ALL_TOPICS),
            "disclaimer": DISCLAIMER,
            "cost": 0.0,
        }

    def summary(self) -> dict:
        return {
            "gate": self.gate(),
            "areas": {
                area: list(topics)
                for area, topics in REQUIRED_TOPICS.items()},
            "execution_statuses": list(EXECUTION_STATUSES),
            "view_states": list(VIEW_STATES),
            "trace_stages": list(TRACE_STAGES),
            "event_categories": list(EVENT_CATEGORIES),
            "cost": 0.0,
        }
