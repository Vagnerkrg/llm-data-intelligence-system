"""Append-only JSONL audit repository with hash-chain verification (#97).

Tamper-evidence: each event hashes previous_hash + canonical payload.
Altering, removing or reordering a stored event breaks verify_chain().
This detects tampering; it does not prevent a writer with file access.
"""
from __future__ import annotations

import json
import os
from dataclasses import replace
from datetime import datetime, timezone

from .core import AuditEvent


class AuditRepository:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> list[AuditEvent]:
        if not os.path.exists(self.path):
            return []
        events = []
        with open(self.path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    events.append(AuditEvent.from_dict(json.loads(line)))
        return events

    def append(self, event: AuditEvent) -> AuditEvent:
        existing = self.load()
        previous = existing[-1].event_hash if existing else ""
        chained = replace(event, previous_hash=previous)
        chained = replace(chained, event_hash=chained.compute_hash())
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(chained.to_dict(),
                                    ensure_ascii=False) + "\n")
        return chained

    def verify_chain(self) -> dict:
        events = self.load()
        previous = ""
        for index, event in enumerate(events):
            if event.previous_hash != previous:
                return {"valid": False, "events": len(events),
                        "broken_at": index, "reason": "previous_hash"}
            if event.compute_hash() != event.event_hash:
                return {"valid": False, "events": len(events),
                        "broken_at": index, "reason": "event_hash"}
            previous = event.event_hash
        return {"valid": True, "events": len(events), "broken_at": None}

    def query(self, *, execution_id=None, actor=None, resource=None,
              action=None, event_type=None, since=None, until=None,
              limit: int = 100) -> list[AuditEvent]:
        results = []
        for event in self.load():
            if execution_id and event.context.execution_id != execution_id:
                continue
            if actor and event.actor.principal_id != actor:
                continue
            if resource and resource not in (
                    event.resource.resource_type,
                    event.resource.resource_id):
                continue
            if action and event.action.name != action:
                continue
            if event_type and event.event_type.value != event_type:
                continue
            stamp = _parse(event.timestamp)
            if since and stamp < _parse(since):
                continue
            if until and stamp > _parse(until):
                continue
            results.append(event)
        return results[-max(1, limit):]


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed
