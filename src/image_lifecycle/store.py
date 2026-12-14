"""JSONL audit store with replay (issue #124)."""
from __future__ import annotations
import json,os
from .policy import reject_secret_fields

class ImageStore:
    def __init__(self,path):
        self.path=path
    def append(self,record):
        reject_secret_fields(record)
        os.makedirs(os.path.dirname(self.path) or ".",exist_ok=True)
        with open(self.path,"a",encoding="utf-8") as fh:
            fh.write(json.dumps(record,ensure_ascii=False)+chr(10))
    def load(self):
        if not os.path.exists(self.path): return []
        out=[]
        with open(self.path,encoding="utf-8") as fh:
            for line in fh:
                line=line.strip()
                if line: out.append(json.loads(line))
        return out
