"""Alerts derived only from declared registry/policies."""
from __future__ import annotations

from src.service_comm.registry import validate_registry
from src.service_comm.resilience import validate_policy


def evaluate_alerts(services: list, policies: list) -> dict:
    if not services and not policies:
        return {"status": "insufficient data", "alerts": []}
    alerts = []
    for violation in validate_registry(services)["violations"]:
        alerts.append({"severity": "critical", "message": violation})
    for policy in policies:
        result = validate_policy(policy)
        for problem in result["problems"]:
            alerts.append({"severity": "warning",
                           "message": f"{policy.get('consumer')}->"
                                      f"{policy.get('provider')}: {problem}"})
        for warning in result["warnings"]:
            alerts.append({"severity": "info",
                           "message": f"{policy.get('consumer')}->"
                                      f"{policy.get('provider')}: {warning}"})
    return {"status": "ok" if not alerts else "alerts", "alerts": alerts}
