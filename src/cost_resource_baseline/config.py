"""Configuração do baseline de custo/recursos (issue #129). Stdlib, custo 0."""
from __future__ import annotations
import os
from dataclasses import dataclass

ENVIRONMENTS = ("development", "testing", "staging", "production")
RESOURCE_KINDS = ("compute", "memory", "storage", "network",
                  "external_provider", "observability", "registry",
                  "backup", "artifact", "log")
CRITICALITIES = ("critical", "important", "standard", "ephemeral")
COST_CLASSES = ("low", "medium", "high", "unknown")
RETENTION_CLASSES = ("storage", "log", "observability", "artifact",
                     "container_image", "backup")
REQUIRED_TAGS = ("environment", "service", "owner")

@dataclass(frozen=True)
class CostResourceBaselineConfig:
    enabled: bool = True
    warning_utilization: float = 0.80
    critical_utilization: float = 0.95
    usage_stale_hours: float = 24.0
    anomaly_factor: float = 2.0
    store_path: str = "data/cost-resource-baseline/baseline.jsonl"
    cost_usd: float = 0.0

    @classmethod
    def from_env(cls) -> "CostResourceBaselineConfig":
        def b(name, default):
            v = os.getenv(name)
            return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")
        warn = float(os.getenv("LLM_COST_BASELINE_WARNING_UTILIZATION", "0.80"))
        crit = float(os.getenv("LLM_COST_BASELINE_CRITICAL_UTILIZATION", "0.95"))
        if not 0 < warn < crit:
            raise ValueError("warning utilization must be below critical")
        return cls(
            enabled=b("LLM_COST_BASELINE_ENABLED", True),
            warning_utilization=warn,
            critical_utilization=crit,
            usage_stale_hours=max(0.1, float(os.getenv(
                "LLM_COST_BASELINE_USAGE_STALE_HOURS", "24"))),
            anomaly_factor=max(1.1, float(os.getenv(
                "LLM_COST_BASELINE_ANOMALY_FACTOR", "2.0"))),
            store_path=os.getenv("LLM_COST_BASELINE_STORE", cls.store_path),
        )
