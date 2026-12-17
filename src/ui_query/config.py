"""Config for the Query Interface gate (#105)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiQueryConfig:
    store_path: str = "data/ui_query.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiQueryConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_UI_QUERY_STORE", "data/ui_query.jsonl"),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_QUERY_MAX_AGE_DAYS", "180")),
        )
