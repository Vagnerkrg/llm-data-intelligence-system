"""Append-only JSONL audit store with secret-field rejection (#123)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from .config import SECRET_FIELD_HINTS


class CicdStore:
    def __init__(self, path: str):
        self.path = path

    def append(self, event: dict) -> dict:
        for key in event:
            if str(key).lower() in SECRET_FIELD_HINTS:
                raise ValueError(f"secret value field rejected: {key}")
        record = {"at": datetime.now(timezone.utc).isoformat(), **event}
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def replay(self) -> list:
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
