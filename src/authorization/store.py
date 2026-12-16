"""Append-only JSONL store for declared policies; secret fields rejected."""
from __future__ import annotations

import json
import os

from .models import reject_secret_fields


class JsonlStore:
    def __init__(self, path=""):
        self.path = path
        self.records = []
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                for line in handle:
                    if line.strip():
                        self.records.append(json.loads(line))

    def append(self, record: dict):
        reject_secret_fields(record)
        self.records.append(record)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
        return record
