"""Business impact analysis (BIA) for declared critical functions.

Impact is only ever computed from operator-declared inputs. A function
without declared downtime cost or tolerance reports
"insufficient data" instead of an invented number.
"""
from __future__ import annotations

IMPACT_LEVELS = ("critical", "high", "medium", "low")


def analyse_impact(functions: list[dict]) -> dict:
    """Rank critical functions by declared impact.

    Each entry: {name, downtime_cost_per_hour (optional),
    max_tolerable_downtime_hours (optional), users_affected (optional)}.
    Score uses declared values only; missing values stay explicit.
    """
    if not functions:
        return {"status": "insufficient data", "functions": [],
                "reason": "no critical functions declared"}
    analysed = []
    for fn in functions:
        cost = fn.get("downtime_cost_per_hour")
        tolerance = fn.get("max_tolerable_downtime_hours")
        users = fn.get("users_affected")
        declared = [v for v in (cost, tolerance, users) if v is not None]
        if not declared:
            analysed.append({
                "name": fn.get("name", "unnamed"),
                "impact": "insufficient data",
                "score": None,
                "missing": ["downtime_cost_per_hour",
                            "max_tolerable_downtime_hours",
                            "users_affected"]})
            continue
        # Lower tolerance = more critical; score favours high cost,
        # many users, low tolerance. Declared values only.
        score = 0.0
        if cost is not None:
            score += float(cost)
        if users is not None:
            score += float(users)
        if tolerance is not None and float(tolerance) > 0:
            score += 100.0 / float(tolerance)
        if tolerance is not None and float(tolerance) <= 1:
            level = "critical"
        elif tolerance is not None and float(tolerance) <= 4:
            level = "high"
        elif tolerance is not None and float(tolerance) <= 24:
            level = "medium"
        elif tolerance is not None:
            level = "low"
        else:
            level = "insufficient data"
        analysed.append({"name": fn.get("name", "unnamed"),
                         "impact": level, "score": round(score, 2),
                         "missing": [k for k in
                                     ("downtime_cost_per_hour",
                                      "max_tolerable_downtime_hours",
                                      "users_affected")
                                     if fn.get(k) is None]})
    ranked = sorted(analysed,
                    key=lambda f: (f["score"] is None, -(f["score"] or 0)))
    return {"status": "ok", "functions": ranked,
            "critical": [f["name"] for f in ranked
                         if f["impact"] == "critical"]}
