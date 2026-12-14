"""Persistence architecture facade (issue #134)."""
from __future__ import annotations

from src.persistence.config import PersistenceConfig
from src.persistence.integrity import validate_manifest, write_policy
from src.persistence.partitioning import assess_partitioning
from src.persistence.retention import assess_retention
from src.persistence.schema_evolution import check_evolution
from src.persistence.store import PersistenceStore
from src.persistence.taxonomy import assess_taxonomy


class PersistencePlatform:
    def __init__(self, config: PersistenceConfig | None = None):
        self.config = config or PersistenceConfig.from_env()
        self.store = PersistenceStore(self.config.data_dir)

    def dashboard(self, profiles: list | None = None) -> dict:
        profiles = self.config.profiles if profiles is None else profiles
        taxonomy = assess_taxonomy(profiles)
        retention = assess_retention(profiles)
        partitioning = [assess_partitioning(p) for p in profiles]
        write_policies = [write_policy(p) for p in profiles]
        statuses = [taxonomy["status"], retention["status"]] + \
            [p["status"] for p in partitioning] + \
            [w["status"] for w in write_policies]
        if "violations" in statuses:
            status = "violations"
        elif not profiles or "insufficient data" in statuses:
            status = "insufficient data"
        else:
            status = "ok"
        return {
            "status": status,
            "environment": self.config.environment,
            "declared_data_types": sorted(
                {p.get("data_type") for p in profiles}),
            "taxonomy": taxonomy,
            "retention": retention,
            "partitioning": partitioning,
            "write_policies": write_policies,
            "cost_monthly": self.config.cost_monthly,
        }

    def assess(self, profiles: list | None = None) -> dict:
        result = self.dashboard(profiles)
        self.store.append({"event": "assess",
                           "status": result["status"]})
        return result

    def evolution(self, old: dict, new: dict) -> dict:
        result = check_evolution(old, new)
        self.store.append({"event": "schema_evolution",
                           "status": result["status"]})
        return result

    def integrity(self, records: list) -> dict:
        result = validate_manifest(records)
        self.store.append({"event": "integrity",
                           "status": result["status"]})
        return result
