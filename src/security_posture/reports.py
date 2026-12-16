"""Reports for declared security posture (issue #148)."""
from __future__ import annotations
REPORT_KINDS=("summary","dashboard","findings","drift","gate")
def build_report(kind,platform,environment="production"):
    if kind not in REPORT_KINDS: raise ValueError(f"kind must be one of {REPORT_KINDS}")
    if kind=="dashboard": return platform.dashboard(environment)
    if kind=="findings": return platform.findings_list(environment)
    if kind=="drift": return platform.drift(environment)
    if kind=="gate": return platform.gate(environment)
    return {"dashboard":platform.dashboard(environment),
            "gate":platform.gate(environment),"drift":platform.drift(environment)}
