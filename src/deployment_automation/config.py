"""Configuração da automação de deployment (issue #126). Stdlib, custo 0."""
from __future__ import annotations
import os
from dataclasses import dataclass

ENVIRONMENTS = ("development", "staging", "production")
# Promoção só avança um degrau por vez; production exige aprovação humana.
NEXT_ENV = {"development": "staging", "staging": "production"}

@dataclass(frozen=True)
class AutomationConfig:
    enabled: bool = True
    dry_run_default: bool = True          # seguro por padrão: nada executa sem opt-in
    require_production_approval: bool = True
    max_retries: int = 2                  # retries limitados, nunca infinitos
    timeout_seconds: int = 900
    store_path: str = "data/deployment-automation/deployments.jsonl"
    cost_usd: float = 0.0

    @classmethod
    def from_env(cls) -> "AutomationConfig":
        def b(name, default):
            v = os.getenv(name)
            return default if v is None else v.strip().lower() in ("1","true","yes","on")
        return cls(
            enabled=b("LLM_DEPLOY_AUTO_ENABLED", True),
            dry_run_default=b("LLM_DEPLOY_AUTO_DRY_RUN", True),
            require_production_approval=b("LLM_DEPLOY_AUTO_PROD_APPROVAL", True),
            max_retries=max(0, min(5, int(os.getenv("LLM_DEPLOY_AUTO_MAX_RETRIES", "2")))),
            timeout_seconds=max(30, int(os.getenv("LLM_DEPLOY_AUTO_TIMEOUT", "900"))),
            store_path=os.getenv("LLM_DEPLOY_AUTO_STORE", cls.store_path),
        )
