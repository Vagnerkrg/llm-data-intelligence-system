"""JSONL store; secret-looking fields/values are rejected, never stored."""
from __future__ import annotations

import json
import os
import re

_SECRET_FIELD = re.compile(
    r"(secret_value|password|passwd|api[_-]?key|access[_-]?token|"
    r"private[_-]?key|credential_value)", re.IGNORECASE)
_SECRET_VALUE = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:\bBearer\s+\S{8,}))")


def assert_no_secrets(payload, path: str = "") -> None:
    if isinstance(payload, dict):
        for key, value in payload.items():
            if _SECRET_FIELD.search(str(key)):
                raise ValueError(f"secret-like field rejected: {key}")
            assert_no_secrets(value, f"{path}.{key}")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            assert_no_secrets(item, path)
    elif isinstance(payload, str) and _SECRET_VALUE.search(payload):
        raise ValueError("secret-like value rejected")


class JsonlStore:
    def __init__(self, path: str):
        self.path = path

    def append(self, record: dict) -> dict:
        assert_no_secrets(record)
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        return record

    def load(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        records = []
        with open(self.path, encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    records.append(json.loads(line))
        return records
