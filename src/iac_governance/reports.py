"""Reports for IaC governance (issue #131)."""
from __future__ import annotations

def build_report(kind, platform):
    evaluation = platform.evaluate()
    if kind == "summary":
        return platform.dashboard()
    if kind == "gate":
        return evaluation
    if kind == "modules":
        return {"modules": [platform.modules[name] for name in sorted(platform.modules)],
                "cost": 0.0}
    if kind == "environments":
        return {"environments": [platform.environments[env]
                                 for env in sorted(platform.environments)],
                "cost": 0.0}
    if kind == "plans":
        return {"plans": [platform.plans[c] for c in sorted(platform.plans)],
                "cost": 0.0}
    raise ValueError(f"unknown report kind: {kind}")
