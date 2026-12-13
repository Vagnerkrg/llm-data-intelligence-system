"""Network alert rules over declared metrics only."""
from __future__ import annotations

# metric -> (threshold key, comparison). Thresholds are declared by
# the operator; without them the rule reports "insufficient data".
RULES = {
    "blocked_traffic_spike": "blocked_per_minute",
    "connection_failures": "connection_failures_per_minute",
    "dns_failures": "dns_failures_per_minute",
    "tls_failures": "tls_failures_per_minute",
    "network_saturation": "connection_utilisation",
}


def evaluate_alerts(metrics: dict, thresholds: dict) -> dict:
    alerts, unknown = [], []
    for rule, metric in RULES.items():
        value, limit = metrics.get(metric), thresholds.get(metric)
        if value is None or limit is None:
            unknown.append(rule)
        elif value > limit:
            alerts.append({"rule": rule, "metric": metric,
                           "value": value, "threshold": limit})
    return {"alerts": alerts, "insufficient_data": unknown,
            "status": "alert" if alerts else "ok"}
