"""Relatórios do baseline (issue #128)."""
from __future__ import annotations

def build_report(kind, platform):
    ev = platform.evaluate()
    if kind == "summary":
        return {"kind": kind, **platform.dashboard()}
    if kind == "classes":
        return {"kind": kind, "status": ev["status"], "classes": ev["classes"]}
    if kind == "gaps":
        return {"kind": kind, "status": ev["status"],
                "baseline_ready": ev["baseline_ready"],
                "blockers": ev["blockers"]}
    raise ValueError(f"unknown report kind: {kind}")

def render_summary(report):
    lines = [f"Backup/Recovery baseline: {report['status']}",
             f"classified: {report['classified']}/{report['total_classes']}"]
    lines += [f"- blocker: {b}" for b in report["blockers"]]
    return "\n".join(lines)
