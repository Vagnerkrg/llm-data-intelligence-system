"""Configuration for the UI Release Readiness gate (issue #118)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiReleaseConfig:
    store_path: str = "data/ui_release_declarations.jsonl"
    declaration_max_age_days: int = 90

    @classmethod
    def from_env(cls) -> "UiReleaseConfig":
        return cls(
            store_path=os.environ.get("LLM_UI_RELEASE_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_RELEASE_MAX_AGE_DAYS", cls.declaration_max_age_days)),
        )
