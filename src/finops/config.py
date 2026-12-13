"""FinOps configuration (V1.32 #162).

Budgets and prices are operator-declared only. A budget of 0.0
means "not declared" and yields "insufficient data" instead of a
fabricated limit. Local development therefore costs 0.0.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping

ENVIRONMENTS = ("development", "testing", "staging", "production")
CATEGORIES = ("compute", "data", "network", "ai", "monitoring", "other")
RESOURCE_TYPES = ("instance", "database", "cache", "worker", "storage", "other")


@dataclass(frozen=True)
class FinOpsConfig:
    environment: str = "development"
    data_dir: str = "data/finops"
    currency: str = ""  # operator-declared label; empty = undeclared
    monthly_budgets: Mapping = field(default_factory=lambda: {
        env: 0.0 for env in ENVIRONMENTS})  # 0.0 = not declared
    budget_alert_fraction: float = 0.8
    anomaly_threshold_fraction: float = 0.5  # +50% over median day
    regression_threshold_fraction: float = 0.2
    idle_days: float = 7.0
    idle_utilization_percent: float = 5.0
    approval_threshold: float = 0.0  # 0.0 = every estimate needs approval
    budget_owner: str = ""
    resource_owner: str = ""
    max_instances: int = 8
    max_storage_gb: float = 0.0  # 0.0 = not declared
    max_tokens_per_day: float = 0.0  # 0.0 = not declared
    max_workers: int = 8
    retention_days: int = 365

    def budget_for(self, environment: str) -> float:
        return float(self.monthly_budgets.get(environment, 0.0))

    def to_dict(self) -> dict:
        return {
            "environment": self.environment,
            "data_dir": self.data_dir,
            "currency": self.currency or None,
            "monthly_budgets": dict(self.monthly_budgets),
            "budget_alert_fraction": self.budget_alert_fraction,
            "anomaly_threshold_fraction": self.anomaly_threshold_fraction,
            "regression_threshold_fraction": self.regression_threshold_fraction,
            "idle_days": self.idle_days,
            "idle_utilization_percent": self.idle_utilization_percent,
            "approval_threshold": self.approval_threshold,
            "budget_owner": self.budget_owner or None,
            "resource_owner": self.resource_owner or None,
            "max_instances": self.max_instances,
            "max_storage_gb": self.max_storage_gb,
            "max_tokens_per_day": self.max_tokens_per_day,
            "max_workers": self.max_workers,
            "retention_days": self.retention_days,
        }

    @classmethod
    def from_env(cls, environ=None) -> "FinOpsConfig":
        env = os.environ if environ is None else environ
        def f(name, default):
            try:
                return float(env.get(name, default))
            except (TypeError, ValueError):
                return float(default)
        def i(name, default):
            try:
                return int(float(env.get(name, default)))
            except (TypeError, ValueError):
                return int(default)
        environment = env.get("LLM_FINOPS_ENVIRONMENT", "development")
        if environment not in ENVIRONMENTS:
            environment = "development"
        budgets = {
            name: f(f"LLM_FINOPS_BUDGET_{name.upper()}", 0.0)
            for name in ENVIRONMENTS
        }
        return cls(
            environment=environment,
            data_dir=env.get("LLM_FINOPS_DATA_DIR", "data/finops"),
            currency=env.get("LLM_FINOPS_CURRENCY", ""),
            monthly_budgets=budgets,
            budget_alert_fraction=f("LLM_FINOPS_BUDGET_ALERT_FRACTION", 0.8),
            anomaly_threshold_fraction=f("LLM_FINOPS_ANOMALY_THRESHOLD", 0.5),
            regression_threshold_fraction=f("LLM_FINOPS_REGRESSION_THRESHOLD", 0.2),
            idle_days=f("LLM_FINOPS_IDLE_DAYS", 7.0),
            idle_utilization_percent=f("LLM_FINOPS_IDLE_UTILIZATION_PERCENT", 5.0),
            approval_threshold=f("LLM_FINOPS_APPROVAL_THRESHOLD", 0.0),
            budget_owner=env.get("LLM_FINOPS_BUDGET_OWNER", ""),
            resource_owner=env.get("LLM_FINOPS_RESOURCE_OWNER", ""),
            max_instances=i("LLM_FINOPS_MAX_INSTANCES", 8),
            max_storage_gb=f("LLM_FINOPS_MAX_STORAGE_GB", 0.0),
            max_tokens_per_day=f("LLM_FINOPS_MAX_TOKENS_PER_DAY", 0.0),
            max_workers=i("LLM_FINOPS_MAX_WORKERS", 8),
            retention_days=i("LLM_FINOPS_RETENTION_DAYS", 365),
        )
