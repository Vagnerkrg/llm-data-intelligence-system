"""Append-only JSONL store for BC events (activations, updates)."""
from __future__ import annotations

import json
import time
from pathlib import Path


class BusinessContinuityStore:
    def __init__(self, data_dir: str):
        self.path = Path(data_dir) / "bc-events.jsonl"

    def record(self, kind: str, payload: dict) -> dict:
        event = {"kind": kind, "recorded_at": time.time(), **payload}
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
