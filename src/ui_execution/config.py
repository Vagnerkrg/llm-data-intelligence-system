"""Config for the Execution Dashboard gate (#106)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiExecutionConfig:
    store_path: str = "data/ui_execution.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiExecutionConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_UI_EXECUTION_STORE", "data/ui_execution.jsonl"),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_EXECUTION_MAX_AGE_DAYS", "180")),
        )
