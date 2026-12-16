"""Config for the Authentication & Authorization UI gate (#104)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiAuthConfig:
    store_path: str = "data/ui_auth.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiAuthConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_UI_AUTH_STORE", "data/ui_auth.jsonl"),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_AUTH_MAX_AGE_DAYS", "180")),
        )
