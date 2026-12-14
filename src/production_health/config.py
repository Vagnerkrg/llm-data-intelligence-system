"""Configuração de Production Health (issue #127). Stdlib, custo 0."""
from __future__ import annotations
import os
from dataclasses import dataclass

COMPONENTS = ("api", "ui", "agent_runtime", "cognitive_pipeline",
              "database", "storage", "external_providers", "observability")
CHECK_TYPES = ("liveness", "readiness", "startup", "dependency")
STATES = ("healthy", "degraded", "unavailable", "unknown")

@dataclass(frozen=True)
class ProductionHealthConfig:
    enabled: bool = True
    freshness_seconds: int = 300
    min_coverage: float = 0.8
    max_check_timeout_ms: int = 5000
    store_path: str = "data/production-health/health.jsonl"
    cost_usd: float = 0.0

    @classmethod
    def from_env(cls) -> "ProductionHealthConfig":
        def b(name, default):
            v = os.getenv(name)
            return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")
        return cls(
            enabled=b("LLM_PROD_HEALTH_ENABLED", True),
            freshness_seconds=max(30, int(os.getenv("LLM_PROD_HEALTH_FRESHNESS_SECONDS", "300"))),
            min_coverage=min(1.0, max(0.0, float(os.getenv("LLM_PROD_HEALTH_MIN_COVERAGE", "0.8")))),
            max_check_timeout_ms=max(100, int(os.getenv("LLM_PROD_HEALTH_MAX_TIMEOUT_MS", "5000"))),
            store_path=os.getenv("LLM_PROD_HEALTH_STORE", cls.store_path),
        )
