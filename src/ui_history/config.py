"""Config for the Execution History gate (#110)."""
from __future__ import annotations
import os
from dataclasses import dataclass
@dataclass(frozen=True)
class UiHistoryConfig:
    store_path: str = "data/ui_history.jsonl"
    declaration_max_age_days: int = 180
    @classmethod
    def from_env(cls):
        return cls(store_path=os.environ.get("LLM_UI_HISTORY_STORE","data/ui_history.jsonl"),declaration_max_age_days=int(os.environ.get("LLM_UI_HISTORY_MAX_AGE_DAYS","180")))
