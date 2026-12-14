"""Reports for compose-local validation (issue #122)."""
from __future__ import annotations
def build_report(kind,platform):
    if kind=="summary": return platform.dashboard()
    if kind=="history": return {"events":platform.store.events,"cost":0.0}
    raise ValueError(f"unknown report kind {kind!r}")
