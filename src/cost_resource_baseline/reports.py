"""Relatórios do baseline (issue #129)."""
from __future__ import annotations

def build_report(kind, platform):
    ev = platform.evaluate()
    if kind == "summary":
        return {"kind": kind, **platform.dashboard()}
    if kind == "resources":
        return {"kind": kind, "status": ev["status"],
                "resources": ev["resources"]}
    if kind == "retention":
        return {"kind": kind, "status": ev["status"],
                "retention_days": {env: p["retention_days"]
                                   for env, p in platform.policies.items()}}
    if kind == "thresholds":
        return {"kind": kind, "status": ev["status"],
                "blockers": ev["blockers"], "warnings": ev["warnings"],
                "environments": ev["environments"]}
    if kind == "cleanup":
        return {"kind": kind, **platform.cleanup_plan()}
    raise ValueError(f"unknown report kind: {kind}")

def render_summary(report):
    lines = [f"Cost/resource baseline: {report['status']}",
             f"policies: {report['policies']} resources: {report['resources']} "
             f"usage samples: {report['usage_samples']}"]
    lines += [f"- blocker: {b}" for b in report["blockers"]]
    lines += [f"- warning: {w}" for w in report["warnings"]]
    return "\n".join(lines)
