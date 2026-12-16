"""Reports from declared cycle data only."""
from __future__ import annotations

KINDS = ("summary","opportunities","savings","exceptions","reviews")

def build_report(kind, platform):
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    dash = platform.dashboard()
    if kind == "summary":
        return {"kind": kind, **dash}
    if kind == "opportunities":
        return {"kind": kind, "status": dash["status"],
                "opportunities": [o.to_dict() for o in platform.opportunities.values()],
                "cost": 0.0}
    if kind == "savings":
        rows = []
        for o in platform.opportunities.values():
            v = o.verification or {}
            rows.append({"id": o.id, "state": o.state,
                         "baseline_cost": o.baseline_cost,
                         "estimated_saving": o.estimated_saving,
                         "measured_cost": v.get("measured_cost"),
                         "realized_saving": v.get("realized_saving"),
                         "variance_vs_estimate": v.get("variance_vs_estimate")})
        return {"kind": kind, "status": dash["status"], "rows": rows,
                "declared_estimated_savings": dash.get("declared_estimated_savings", {}),
                "measured_realized_savings": dash.get("measured_realized_savings", {}),
                "note": "savings only from declared baseline and declared measurement",
                "cost": 0.0}
    if kind == "exceptions":
        return {"kind": kind, "status": "ok" if platform.exceptions else "insufficient data",
                "exceptions": list(platform.exceptions.values()), "cost": 0.0}
    return {"kind": kind, "status": "ok" if platform.reviews else "insufficient data",
            "reviews": platform.reviews, "cost": 0.0}
