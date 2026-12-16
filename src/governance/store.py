"""Append-only JSONL store of governance decisions (issue #98)."""
from __future__ import annotations

import json
import os

from .core import GovernanceDecision, _reject_secret_fields


class GovernanceStore:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> list[GovernanceDecision]:
        if not os.path.exists(self.path):
            return []
        records = []
        with open(self.path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    records.append(GovernanceDecision.from_dict(
                        json.loads(line)))
        return records

    def append(self, decision: GovernanceDecision) -> None:
        payload = decision.to_dict()
        payload.pop("receipt", None)  # receipts are never persisted
        _reject_secret_fields({k: v for k, v in payload.items()
                               if k != "receipt"})
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
