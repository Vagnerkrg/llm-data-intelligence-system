"""Configuration for the Cognitive Dashboard gate (issue #116)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiCognitiveDashboardConfig:
    store_path: str = "data/ui_cognitive_dashboard_declarations.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiCognitiveDashboardConfig":
        return cls(
            store_path=os.environ.get("LLM_UI_COGNITIVE_DASHBOARD_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_COGNITIVE_DASHBOARD_MAX_AGE_DAYS", cls.declaration_max_age_days)),
        )
