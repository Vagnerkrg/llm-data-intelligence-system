"""Relatórios de Production Health (issue #127)."""
from __future__ import annotations

def build_report(kind, platform, now=None):
    if kind == "summary":
        d = platform.dashboard(now)
        return {"kind": kind, "status": d["status"],
                "ready": d["readiness"]["ready"],
                "coverage": d["health"]["coverage"],
                "findings": len(d["alerts"]["findings"]), "cost_usd": 0.0}
    if kind == "health":
        return {"kind": kind, **platform.health(now)}
    if kind == "readiness":
        return {"kind": kind, **platform.readiness(now)}
    if kind == "metrics":
        return {"kind": kind, **platform.metrics()}
    if kind == "alerts":
        return {"kind": kind, **platform.alerts(now)}
    raise ValueError(f"unknown report kind: {kind}")

def render_summary(report):
    return (f"production-health: status={report['status']} "
            f"ready={report.get('ready')} coverage={report.get('coverage')} "
            f"findings={report.get('findings')}")
