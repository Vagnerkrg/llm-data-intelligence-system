"""JSONL audit store (persistence/access/migration/backup events)."""
from __future__ import annotations

import json
import time
from pathlib import Path

EVENT_KINDS = {"access", "modification", "deletion", "migration",
               "backup", "restore", "recovery", "governance"}


class DatabaseStore:
    def __init__(self, data_dir: str):
        self.path = Path(data_dir) / "database-audit.jsonl"

    def record(self, kind: str, detail: dict) -> dict:
        if kind not in EVENT_KINDS:
            raise ValueError(f"unknown audit kind {kind!r}")
        event = {"ts": time.time(), "kind": kind, "detail": detail}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event) + "\n")
        return event

    def events(self, kind: str | None = None) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            if kind is None or event.get("kind") == kind:
                out.append(event)
        return out
