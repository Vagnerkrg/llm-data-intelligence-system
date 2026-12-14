"""JSONL store for evidence, waivers and audit (V1.32 #163)."""
from __future__ import annotations

import json
import os


class ReadinessStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir

    def _path(self, name: str) -> str:
        return os.path.join(self.data_dir, name)

    def append(self, name: str, record: dict) -> None:
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self._path(name), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read(self, name: str) -> list:
        path = self._path(name)
        if not os.path.exists(path):
            return []
        rows = []
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return rows

    def evidence(self) -> list:
        return self.read("evidence.jsonl")

    def waivers(self) -> list:
        return self.read("waivers.jsonl")

    def audit(self, action: str, detail: dict) -> None:
        self.append("audit.jsonl", {"action": action, **detail})
