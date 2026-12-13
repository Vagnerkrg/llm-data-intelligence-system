"""Facade for the database model."""
from __future__ import annotations

from src.database.catalog import LOCAL_SERVICES, validate_catalog
from src.database.config import DatabaseConfig
from src.database.governance import validate_governance
from src.database.health import evaluate_health, growth
from src.database.migrations import plan_migration
from src.database.store import DatabaseStore


class DatabasePlatform:
    def __init__(self, config: DatabaseConfig | None = None,
                 services: list[dict] | None = None,
                 policies: list[dict] | None = None,
                 samples: list[dict] | None = None):
        self.config = config or DatabaseConfig.from_env()
        self.services = services if services is not None else list(
            LOCAL_SERVICES)
        self.policies = policies or []
        self.samples = samples or []
        self.store = DatabaseStore(self.config.data_dir)

    def dashboard(self) -> dict:
        latest = self.samples[-1] if self.samples else {}
        return {
            "environment": self.config.environment,
            "catalog": validate_catalog(self.services),
            "governance": validate_governance(self.policies),
            "health": evaluate_health(latest, self.config),
            "growth": {
                "storage": growth(self.samples, "storage_used"),
                "connections": growth(self.samples,
                                      "connections_used"),
                "cost": growth(self.samples, "cost_monthly"),
            },
            "cost_monthly": latest.get("cost_monthly", 0.0)
            if self.config.environment == "local" else
            latest.get("cost_monthly"),
        }

    def plan_migration(self, migration: dict) -> dict:
        plan = plan_migration(migration)
        self.store.record("migration", {
            "version": plan["version"], "valid": plan["valid"],
            "approval_required": plan["approval_required"]})
        return plan

    def audit(self, kind: str, detail: dict) -> dict:
        return self.store.record(kind, detail)
