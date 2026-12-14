"""Reports (issue #124)."""
from __future__ import annotations
def build_report(kind,platform):
    if kind=="dashboard": return platform.dashboard()
    if kind=="retention": return platform.retention()
    if kind=="images":
        if not platform.images:
            return {"status":"insufficient data","images":[]}
        return {"status":"ok","images":[
            {"repository":i.get("repository"),"tag":i.get("tag"),
             "digest":i.get("digest"),"environments":i.get("environments") or [],
             **platform.validate(i)} for i in platform.images]}
    return {"status":"unknown_report","kind":kind,
            "available":["dashboard","retention","images"]}
