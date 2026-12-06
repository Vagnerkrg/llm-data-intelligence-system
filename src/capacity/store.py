"""JSONL persistence for capacity samples/decisions (V1.32 #150)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from src.capacity.scaling import ScalingDecision
from src.capacity.telemetry import CapacitySample


class CapacityStore:
    """Append-only JSONL store under the configured data directory."""

    def __init__(self, data_dir: str):
        self.data_dir = Path(data_dir)
        self.samples_path = self.data_dir / "samples.jsonl"
        self.decisions_path = self.data_dir / "decisions.jsonl"

    def _append(self, path: Path, payload: dict) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def _read(self, path: Path) -> list[dict]:
        if not path.exists():
            return []
        rows: list[dict] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # a torn line never breaks reporting
        return rows

    def add_sample(self, sample: CapacitySample) -> None:
        self._append(self.samples_path, sample.to_dict())

    def samples(self) -> list[CapacitySample]:
        return [CapacitySample.from_dict(row) for row in self._read(self.samples_path)]

    def add_decision(self, decision: ScalingDecision) -> None:
        self._append(self.decisions_path, decision.to_dict())

    def decisions(self) -> list[dict]:
        return self._read(self.decisions_path)


def default_store(data_dir: str) -> CapacityStore:
    return CapacityStore(os.path.expanduser(data_dir))
