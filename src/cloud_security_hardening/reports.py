"""Reports for the cloud security hardening baseline (issue #130)."""
from __future__ import annotations

def build_report(kind, platform):
    evaluation = platform.evaluate()
    if kind == "summary":
        return {"kind": kind, "evaluation": evaluation,
                "disclaimer": platform.disclaimer}
    if kind == "services":
        return {"kind": kind, "services": platform.services,
                "blockers": evaluation["blockers"]}
    if kind == "policies":
        return {"kind": kind, "policies": platform.policies,
                "blockers": evaluation["blockers"]}
    if kind == "controls":
        return {"kind": kind, "controls": platform.controls,
                "coverage": evaluation["control_coverage"]}
    if kind == "gaps":
        return {"kind": kind, "gaps": evaluation["blockers"],
                "status": evaluation["status"]}
    raise ValueError(f"unknown report kind: {kind}")
