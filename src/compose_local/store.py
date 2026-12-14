"""JSONL audit store with replay (issue #122)."""
from __future__ import annotations
import json,os
from .models import _reject_secrets
class ComposeStore:
    def __init__(self,path): self.path=path; self.events=[]
    def append(self,event):
        _reject_secrets(event); self.events.append(event)
        d=os.path.dirname(self.path)
        if d: os.makedirs(d,exist_ok=True)
        with open(self.path,"a",encoding="utf-8") as fh: fh.write(json.dumps(event)+chr(10))
    def replay(self):
        self.events=[]
        if os.path.exists(self.path):
            with open(self.path,encoding="utf-8") as fh:
                for line in fh:
                    if line.strip(): self.events.append(json.loads(line))
        return self.events
