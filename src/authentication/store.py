from __future__ import annotations

import json
from pathlib import Path

from .models import reject_secrets


class JsonlStore:
    """Append-only JSONL store; secret-like fields are rejected, never saved."""

    def __init__(self, path: str = ""):
        self.path = Path(path) if path else None
        self.records: list[dict] = []
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.records.append(json.loads(line))

    def append(self, record: dict) -> None:
        reject_secrets(record)
        self.records.append(record)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
