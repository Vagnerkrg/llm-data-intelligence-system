"""Network policy evaluation with audit entries (no secrets logged)."""
from __future__ import annotations

import time


def evaluate_policy(rules: list[dict], flow: dict,
                    environment: str = "development") -> dict:
    """Deny by default; first matching allow rule wins.

    A rule matches on source/destination segment and port when declared.
    The audit entry records source, destination, port, protocol,
    action, timestamp and environment -- never payloads or secrets.
    """
    action, matched = "deny", None
    for rule in rules:
        if rule.get("action") != "allow":
            continue
        if rule.get("source") not in (None, flow.get("source")):
            continue
        if rule.get("destination") not in (None, flow.get("destination")):
            continue
        if rule.get("port") not in (None, flow.get("port")):
            continue
        action, matched = "allow", rule.get("name")
        break
    return {
        "action": action,
        "matched_rule": matched,
        "audit": {
            "source": flow.get("source"),
            "destination": flow.get("destination"),
            "port": flow.get("port"),
            "protocol": flow.get("protocol", "tcp"),
            "action": action,
            "timestamp": time.time(),
            "environment": environment,
        },
    }
