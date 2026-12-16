from __future__ import annotations
import json
from pathlib import Path
from .models import SECRET_HINTS

def reject_secrets(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = str(k).lower()
            if any(h in key for h in SECRET_HINTS) and v not in (None, "", False):
                raise ValueError(f"secret-like field rejected: {path}{k}")
            reject_secrets(v, path + str(k) + ".")
    elif isinstance(obj, list):
        for i in obj: reject_secrets(i, path)

class JsonlStore:
    def __init__(self, path=""):
        self.path = Path(path) if path else None
        self.records = []
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip(): self.records.append(json.loads(line))
    def append(self, record):
        reject_secrets(record)
        self.records.append(record)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, sort_keys=True) + "\n")
