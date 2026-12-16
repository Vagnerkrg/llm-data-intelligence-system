"""JSONL declaration store; secret-like values are rejected (#96)."""
from __future__ import annotations

import json
import re
from pathlib import Path

_SECRET_VALUE = re.compile(
    r"(?i)(bearer\s+\S+|\b(sk|ghp|xox[baprs])-[A-Za-z0-9_-]{8,}|"
    r"(api[_-]?key|token|secret|password)\s*[:=]\s*\S+)")


def assert_no_secrets(payload) -> None:
    text = json.dumps(payload, default=str)
    if _SECRET_VALUE.search(text):
        raise ValueError("declaration must carry metadata only, no secrets")


class JsonlStore:
    def __init__(self, path: str):
        self.path = Path(path)

    def load(self) -> list:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in
                self.path.read_text().splitlines() if line.strip()]

    def append(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as handle:
            handle.write(json.dumps(record) + "\n")
