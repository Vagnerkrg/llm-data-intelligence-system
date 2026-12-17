"""Configuration for the UI documentation gate (issue #113)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiDocsConfig:
    store_path: str = "data/ui_docs_declarations.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiDocsConfig":
        return cls(
            store_path=os.environ.get("LLM_UI_DOCS_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_DOCS_MAX_AGE_DAYS", cls.declaration_max_age_days)),
        )
