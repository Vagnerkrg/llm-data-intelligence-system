"""JSONL audit store for telemetry policy assessments."""
from __future__ import annotations

import json
import os
import time


class TelemetryStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.path = os.path.join(data_dir, "telemetry_audit.jsonl")

    def record(self, event: str, payload: dict) -> dict:
        entry = {"ts": time.time(), "event": event, "payload": payload}
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def history(self, limit: int = 50) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as handle:
            lines = [line for line in handle if line.strip()]
        return [json.loads(line) for line in lines[-limit:]]
