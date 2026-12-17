"""Config for the UI States gate (#111)."""
from __future__ import annotations
import os
from dataclasses import dataclass
@dataclass(frozen=True)
class UiStatesConfig:
    store_path: str = "data/ui_states.jsonl"
    declaration_max_age_days: int = 180
    @classmethod
    def from_env(cls):
        return cls(store_path=os.environ.get("LLM_UI_STATES_STORE","data/ui_states.jsonl"),declaration_max_age_days=int(os.environ.get("LLM_UI_STATES_MAX_AGE_DAYS","180")))
