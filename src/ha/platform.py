"""HA facade (issue #132): dashboard, assessment, failover plans.

Local/provider-neutral model only. Nothing provisions infrastructure
or executes a failover. Monthly cost is 0.0 by construction.
Deliberately does not duplicate capacity planning (#150), autoscaling
(#160) or networking/load balancing (#156): this module only answers
"are we redundant, healthy, and what is the planned failover?".
"""
from __future__ import annotations

from src.ha import alerts as alerts_mod
from src.ha import degradation, failover, health, topology
from src.ha.config import HAConfig
from src.ha.store import HAStore


class HAPlatform:
    def __init__(self, config: HAConfig | None = None):
        self.config = config or HAConfig.from_env()
        self.store = HAStore(self.config.data_dir)

    def _totals(self, services: list) -> tuple[int, int, int]:
        healthy = total = 0
        zones: set[str] = set()
        for service in services:
            for replica in service.get("replicas") or []:
                if not isinstance(replica, dict):
                    continue
                total += 1
                if replica.get("healthy", True):
                    healthy += 1
                    zones.add(str(replica.get("zone") or "zone-unknown"))
        return healthy, total, len(zones)

    def dashboard(self) -> dict:
        topo = topology.assess_topology(
            self.config.services, self.config.min_replicas,
            self.config.min_zones)
        healthy, total, zones = self._totals(self.config.services)
        return {
            "environment": self.config.environment,
            "ha_status": topo["status"],
            "services": topo["services"],
            "quorum": health.quorum(healthy, total),
            "degradation": degradation.degradation_level(healthy, total),
            "alerts": alerts_mod.evaluate_alerts({
                "replicas_healthy": healthy or None,
                "replicas_total": total or None,
                "zones_healthy": zones or None,
                "availability": None,
                "availability_target": self.config.availability_target,
            }),
            "monthly_cost": 0.0,
            "mode": "local model, recommendation-only",
        }

    def assess(self, services: list | None = None,
               up_samples: int | None = None,
               total_samples: int | None = None) -> dict:
        services = self.config.services if services is None else services
        topo = topology.assess_topology(
            services, self.config.min_replicas, self.config.min_zones)
        healthy, total, zones = self._totals(services)
        avail = health.availability(
            up_samples, total_samples, self.config.availability_target)
        result = {
            "ha_status": topo["status"],
            "services": topo["services"],
            "quorum": health.quorum(healthy, total),
            "availability": avail,
            "degradation": degradation.degradation_level(healthy, total),
            "alerts": alerts_mod.evaluate_alerts({
                "replicas_healthy": healthy or None,
                "replicas_total": total or None,
                "zones_healthy": zones or None,
                "availability": avail["availability"],
                "availability_target": self.config.availability_target,
            }),
            "monthly_cost": 0.0,
        }
        self.store.record("assessment", {
            "ha_status": result["ha_status"],
            "availability": avail["availability"],
        })
        return result

    def failover_plan(self, service_name: str,
                      failed_zone: str | None = None) -> dict:
        for service in self.config.services:
            if isinstance(service, dict) and \
                    service.get("name") == service_name:
                return failover.failover_plan(
                    service, failed_zone, self.config.min_replicas,
                    self.config.min_zones)
        return {"service": service_name, "status": "insufficient data",
                "executes": False, "requires_human_approval": True,
                "steps": [], "survivors": []}
