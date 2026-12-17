"""Config for the UI Integration gate (#112)."""
from __future__ import annotations
import os
from dataclasses import dataclass
@dataclass(frozen=True)
class UiIntegrationConfig:
    store_path: str = "data/ui_integration.jsonl"
    declaration_max_age_days: int = 180
    @classmethod
    def from_env(cls):
        return cls(store_path=os.environ.get("LLM_UI_INTEGRATION_STORE","data/ui_integration.jsonl"),declaration_max_age_days=int(os.environ.get("LLM_UI_INTEGRATION_MAX_AGE_DAYS","180")))
