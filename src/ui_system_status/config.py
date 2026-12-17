"""Configuration for the UI system status gate (issue #114)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiSystemStatusConfig:
    store_path: str = "data/ui_system_status_declarations.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiSystemStatusConfig":
        return cls(
            store_path=os.environ.get("LLM_UI_SYSTEM_STATUS_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_SYSTEM_STATUS_MAX_AGE_DAYS", cls.declaration_max_age_days)),
        )
