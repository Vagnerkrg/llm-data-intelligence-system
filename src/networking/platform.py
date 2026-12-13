"""Networking facade (V1.32 #156): dashboard, metrics, evaluations.

Local/provider-neutral model only. Decisions are recommendation-only:
nothing here provisions cloud resources, changes DNS/firewall rules or
moves real traffic. Monthly cost is 0.0 by construction.
"""
from __future__ import annotations

from src.networking import alerts as alerts_mod
from src.networking import load_balancer, policies, tls, topology
from src.networking.config import NetworkingConfig
from src.networking.store import NetworkingStore


class NetworkingPlatform:
    def __init__(self, config: NetworkingConfig | None = None):
        self.config = config or NetworkingConfig.from_env()
        self.store = NetworkingStore(self.config.data_dir)

    def dashboard(self) -> dict:
        topo = topology.validate_topology(self.config.services)
        return {
            "environment": self.config.environment,
            "network_health": topo["status"],
            "segments": topo["segments"],
            "violations": topo["violations"],
            "egress_allowlist": list(self.config.egress_allowlist),
            "capacity": self.capacity(),
            "monthly_cost": 0.0,
            "mode": "local model, recommendation-only",
        }

    def capacity(self, connections: float | None = None,
                 bandwidth_mbps: float | None = None) -> dict:
        def _util(used, cap):
            if used is None or not cap:
                return None
            return round(used / cap, 4)

        return {
            "connection_capacity": self.config.connection_capacity,
            "bandwidth_mbps_capacity": self.config.bandwidth_mbps_capacity,
            "connection_utilisation": _util(
                connections, self.config.connection_capacity),
            "bandwidth_utilisation": _util(
                bandwidth_mbps, self.config.bandwidth_mbps_capacity),
            "status": ("ok" if self.config.connection_capacity
                       else "insufficient data"),
        }

    def metrics(self) -> dict:
        events = self.store.events()
        denied = sum(1 for e in events
                     if e.get("audit", {}).get("action") == "deny")
        return {"audit_events": len(events), "denied_flows": denied,
                "monthly_cost": 0.0}

    def evaluate_flow(self, rules: list[dict], flow: dict) -> dict:
        result = policies.evaluate_policy(rules, flow, self.config.environment)
        self.store.record("policy", {"audit": result["audit"],
                                     "matched_rule": result["matched_rule"]})
        return result

    def egress(self, host: str) -> dict:
        return topology.check_egress(host, self.config.egress_allowlist)

    def select_backend(self, backends: list[dict],
                       strategy: str = "least-connections") -> dict:
        return load_balancer.select_backend(backends, strategy)

    def certificates(self, certificates: list[dict]) -> dict:
        return tls.certificate_status(certificates, self.config.tls_warn_days)

    def alerts(self, metrics: dict, thresholds: dict) -> dict:
        return alerts_mod.evaluate_alerts(metrics, thresholds)
