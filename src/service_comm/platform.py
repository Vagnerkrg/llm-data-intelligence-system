"""Facade: declared service communication design checks."""
from __future__ import annotations

from src.service_comm.alerts import evaluate_alerts
from src.service_comm.config import ServiceCommConfig
from src.service_comm.contracts import check_contract
from src.service_comm.registry import discover, validate_registry
from src.service_comm.resilience import backoff_schedule, validate_policy
from src.service_comm.store import ServiceCommStore


class ServiceCommPlatform:
    def __init__(self, config: ServiceCommConfig | None = None):
        self.config = config or ServiceCommConfig.from_env()
        self.store = ServiceCommStore(self.config.data_dir)

    def dashboard(self) -> dict:
        services, policies = self.config.services, self.config.policies
        if not services:
            return {"status": "insufficient data", "services": 0,
                    "policies": len(policies),
                    "cost_monthly": self.config.cost_monthly}
        return {"status": validate_registry(services)["status"],
                "services": len(services), "policies": len(policies),
                "public": [s["name"] for s in services
                           if s.get("visibility") == "public"],
                "alerts": evaluate_alerts(services, policies)["alerts"],
                "cost_monthly": self.config.cost_monthly}

    def assess(self, services=None, policies=None) -> dict:
        services = self.config.services if services is None else services
        policies = self.config.policies if policies is None else policies
        result = {"registry": validate_registry(services),
                  "policies": [validate_policy(p) for p in policies],
                  "alerts": evaluate_alerts(services, policies)}
        self.store.append({"event": "assess",
                           "registry_status": result["registry"]["status"]})
        return result

    def discover(self, name, requires_version=None) -> dict:
        return discover(self.config.services, name, requires_version)

    def contract(self, consumer, provider, endpoint,
                 requires_version=None, method=None) -> dict:
        result = check_contract(self.config.services, consumer, provider,
                                endpoint, requires_version, method)
        self.store.append({"event": "contract", "status": result["status"],
                           "consumer": consumer, "provider": provider})
        return result

    def backoff(self, consumer, provider) -> dict:
        for policy in self.config.policies:
            if policy.get("consumer") == consumer and \
                    policy.get("provider") == provider:
                return backoff_schedule(policy)
        return {"status": "insufficient data", "delays_ms": [],
                "reason": "policy not declared"}
