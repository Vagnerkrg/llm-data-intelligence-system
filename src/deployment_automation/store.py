"""Store JSONL append-only com replay por chave de idempotência."""
from __future__ import annotations
import json
from pathlib import Path

class DeploymentStore:
    def __init__(self, path: str):
        self.path = Path(path)
    def append(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    def all(self) -> list[dict]:
        if not self.path.exists(): return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try: out.append(json.loads(line))
                except json.JSONDecodeError: continue
        return out
    def by_key(self, key: str) -> dict | None:
        found = None
        for rec in self.all():
            if rec.get("key") == key: found = rec
        return found
