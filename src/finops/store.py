"""JSONL store for FinOps records, resources and audit (V1.32 #162)."""
from __future__ import annotations

import json
from pathlib import Path

from src.finops.models import CostRecord, ResourceRecord


class FinOpsStore:
    def __init__(self, data_dir: str):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.costs_path = self.dir / "costs.jsonl"
        self.resources_path = self.dir / "resources.jsonl"
        self.audit_path = self.dir / "audit.jsonl"

    @staticmethod
    def _append(path: Path, payload: dict) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")

    @staticmethod
    def _read(path: Path) -> list:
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

    def add_cost(self, record: CostRecord) -> None:
        self._append(self.costs_path, record.to_dict())

    def costs(self) -> list:
        return [CostRecord.from_dict(r) for r in self._read(self.costs_path)]

    def add_resource(self, record: ResourceRecord) -> None:
        self._append(self.resources_path, record.to_dict())

    def resources(self) -> list:
        latest = {}
        for row in self._read(self.resources_path):
            latest[row["resource_id"]] = ResourceRecord.from_dict(row)
        return list(latest.values())

    def audit(self, event: str, detail: dict) -> None:
        from src.finops.models import _now
        self._append(self.audit_path,
                     {"timestamp": _now(), "event": event, "detail": detail})

    def audit_events(self) -> list:
        return self._read(self.audit_path)
