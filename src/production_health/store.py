"""Store JSONL append-only com replay (issue #127)."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from .models import reject_secret_fields

class ProductionHealthStore:
    def __init__(self, path):
        self.path = Path(path) if path else None

    def append(self, kind, payload):
        reject_secret_fields(payload)
        record = {"kind": kind,
                  "recorded_at": datetime.now(timezone.utc).isoformat(),
                  "payload": payload}
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, sort_keys=True) + "\n")
        return record

    def load(self):
        if self.path is None or not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out
