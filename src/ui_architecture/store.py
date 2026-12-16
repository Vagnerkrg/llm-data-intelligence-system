"""JSONL store with secret-field rejection (issue #101)."""
from __future__ import annotations

import json
import re
from pathlib import Path

_SECRET_KEY = re.compile(
    r"(secret|password|passwd|token|api[_-]?key|credential|private)",
    re.IGNORECASE)
_SECRET_VALUE = re.compile(
    r"(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16})")


def reject_secret_fields(payload, path: str = "") -> None:
    if isinstance(payload, dict):
        for key, value in payload.items():
            if _SECRET_KEY.search(str(key)):
                raise ValueError(f"secret-like field rejected: {path}{key}")
            reject_secret_fields(value, f"{path}{key}.")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            reject_secret_fields(item, path)
    elif isinstance(payload, str) and _SECRET_VALUE.search(payload):
        raise ValueError("secret-like value rejected")


class JsonlStore:
    def __init__(self, path: str):
        self.path = Path(path)
        self.records: list[dict] = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.records.append(json.loads(line))

    def append(self, record: dict) -> None:
        reject_secret_fields(record)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.records.append(record)
