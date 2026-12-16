"""Config for the UI architecture gate (issue #101)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiArchitectureConfig:
    store_path: str = "data/ui_architecture.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiArchitectureConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_UI_ARCHITECTURE_STORE",
                "data/ui_architecture.jsonl"),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_ARCHITECTURE_MAX_AGE_DAYS", "180")),
        )
