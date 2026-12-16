"""Config for the API Client Layer gate (issue #103)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiApiClientConfig:
    store_path: str = "data/ui_api_client.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiApiClientConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_UI_API_CLIENT_STORE", "data/ui_api_client.jsonl"),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_API_CLIENT_MAX_AGE_DAYS", "180")),
        )
