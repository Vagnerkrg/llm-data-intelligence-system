"""Reports over the CI/CD gates platform (issue #123)."""
from __future__ import annotations


def build_report(kind: str, platform) -> dict:
    dash = platform.dashboard()
    if kind == "summary":
        return {"kind": kind, **dash}
    if kind == "gates":
        return {"kind": kind, "required_gates": dash["required_gates"],
                "stages": dash["stages"], "cost": 0.0}
    if kind == "findings":
        events = platform.store.replay()
        return {"kind": kind,
                "last_verdict": dash["last_verdict"],
                "validations_recorded": len(events), "cost": 0.0}
    return {"kind": kind, "verdict": "insufficient data",
            "reason": f"unknown report kind: {kind}", "cost": 0.0}
