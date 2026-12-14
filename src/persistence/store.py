"""JSONL audit store for persistence architecture checks."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class PersistenceStore:
    def __init__(self, data_dir: str):
        self.path = Path(data_dir) / "audit.jsonl"

    def append(self, event: dict) -> dict:
        record = {"ts": datetime.now(timezone.utc).isoformat(), **event}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def read_all(self) -> list:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in
                self.path.read_text(encoding="utf-8").splitlines() if line]
