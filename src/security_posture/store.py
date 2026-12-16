"""Append-only JSONL audit store with replay (issue #148)."""
from __future__ import annotations
import json
from pathlib import Path
from .models import reject_secrets

class SecurityPostureStore:
    def __init__(self,path):
        self.path=Path(path)
    def append(self,record):
        reject_secrets(record)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open("a",encoding="utf-8") as fh:
            fh.write(json.dumps(record,sort_keys=True)+"\n")
    def load(self):
        if not self.path.exists(): return []
        out=[]
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip(): out.append(json.loads(line))
        return out
