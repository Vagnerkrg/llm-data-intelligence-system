"""Configuration for the End-to-End Cognitive User Flow gate (issue #117)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiE2eFlowConfig:
    store_path: str = "data/ui_e2e_flow_declarations.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiE2eFlowConfig":
        return cls(
            store_path=os.environ.get("LLM_UI_E2E_FLOW_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_E2E_FLOW_MAX_AGE_DAYS", cls.declaration_max_age_days)),
        )
