"""Append-only JSONL audit store with replay (issue #131)."""
from __future__ import annotations
import json
from pathlib import Path
from .models import reject_secret_fields

class JsonlStore:
    def __init__(self, path=""):
        self.path = Path(path) if path else None
        self.records = []
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.records.append(json.loads(line))

    def append(self, kind, payload):
        reject_secret_fields(payload)
        record = {"kind": kind, "payload": payload}
        self.records.append(record)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
        return record
