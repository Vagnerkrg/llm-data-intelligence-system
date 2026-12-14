"""Append-only JSONL audit store with replay. Secret-bearing fields are
rejected before anything is written."""
from __future__ import annotations
import json
import os
from datetime import datetime, timezone

from .models import reject_secret_fields

class AuditStore:
    def __init__(self, path):
        self.path = path

    def append(self, event_type, payload):
        reject_secret_fields(payload)
        record = {"type": event_type,
                  "at": datetime.now(timezone.utc).isoformat(),
                  "payload": payload}
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
        return record

    def replay(self):
        if not os.path.exists(self.path):
            return []
        records = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records
