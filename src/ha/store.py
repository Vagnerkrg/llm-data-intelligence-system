"""Append-only JSONL store for HA assessments (local file only)."""
from __future__ import annotations

import json
import os
import time


class HAStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.path = os.path.join(data_dir, "assessments.jsonl")

    def record(self, kind: str, payload: dict) -> dict:
        entry = {"ts": time.time(), "kind": kind, "payload": payload}
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def recent(self, limit: int = 20) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as fh:
            lines = [line for line in fh if line.strip()]
        entries = []
        for line in lines[-limit:]:
            try:
                entries.append(json.loads(line))
            except ValueError:
                continue
        return entries
