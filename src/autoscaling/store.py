"""JSONL store for autoscaling samples and audit events (#160)."""
from __future__ import annotations

import json
from pathlib import Path


class AutoscalingStore:
    def __init__(self, data_dir: str):
        self.dir = Path(data_dir)

    def _append(self, name: str, record: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.dir / name, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _read(self, name: str) -> list[dict]:
        path = self.dir / name
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return rows

    def record_sample(self, sample: dict) -> None:
        self._append("samples.jsonl", sample)

    def record_event(self, event: dict) -> None:
        self._append("events.jsonl", event)

    def samples(self) -> list[dict]:
        return self._read("samples.jsonl")

    def events(self) -> list[dict]:
        return self._read("events.jsonl")
