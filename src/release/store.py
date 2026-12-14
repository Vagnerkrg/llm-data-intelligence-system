"""JSONL store for release evidence, blockers and audit (#164)."""
from __future__ import annotations

import json
from pathlib import Path


class ReleaseStore:
    def __init__(self, data_dir: str):
        self.dir = Path(data_dir)

    def _append(self, name: str, record: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        with (self.dir / name).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _read(self, name: str) -> list[dict]:
        path = self.dir / name
        if not path.exists():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return out

    def add_evidence(self, record: dict) -> None:
        self._append("evidence.jsonl", record)

    def evidence(self) -> list[dict]:
        return self._read("evidence.jsonl")

    def add_blocker(self, record: dict) -> None:
        self._append("blockers.jsonl", record)

    def blockers(self) -> list[dict]:
        return self._read("blockers.jsonl")

    def audit(self, event: str, detail: dict) -> None:
        self._append("audit.jsonl", {"event": event, **detail})
