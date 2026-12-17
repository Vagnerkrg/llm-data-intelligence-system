"""JSONL declaration store; secret-like fields are rejected, never kept."""
from __future__ import annotations

import json
import os

SECRET_HINTS = ("secret", "password", "token", "api_key", "credential",
                "private_key")


def reject_secret_fields(payload, path=""):
    if isinstance(payload, dict):
        for key, value in payload.items():
            lowered = str(key).lower()
            if any(hint in lowered for hint in SECRET_HINTS):
                raise ValueError(f"secret-like field rejected: {path}{key}")
            reject_secret_fields(value, f"{path}{key}.")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            reject_secret_fields(item, path)


class JsonlStore:
    def __init__(self, path: str):
        self.path = path
        self.records = []
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if line:
                        self.records.append(json.loads(line))

    def append(self, record: dict) -> dict:
        reject_secret_fields(record)
        self.records.append(record)
        if self.path:
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record
