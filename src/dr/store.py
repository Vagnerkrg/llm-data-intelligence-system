"""JSONL audit store for DR events (backups, restores, drills)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class DisasterRecoveryStore:
    def __init__(self, data_dir: str | Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "dr_events.jsonl"

    def record(self, kind: str, payload: dict) -> dict:
        event = {"kind": kind,
                 "recorded_at": datetime.now(timezone.utc).isoformat(),
                 **payload}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def events(self, kind: str | None = None) -> list[dict]:
        if not self.path.is_file():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            if kind is None or event.get("kind") == kind:
                out.append(event)
        return out
