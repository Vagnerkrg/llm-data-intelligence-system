"""Config for the Learning & Evolution Views gate (#109)."""
from __future__ import annotations
import os
from dataclasses import dataclass
@dataclass(frozen=True)
class UiLearningEvolutionConfig:
    store_path: str = "data/ui_learning_evolution.jsonl"
    declaration_max_age_days: int = 180
    @classmethod
    def from_env(cls):
        return cls(store_path=os.environ.get("LLM_UI_LEARNING_EVOLUTION_STORE","data/ui_learning_evolution.jsonl"),declaration_max_age_days=int(os.environ.get("LLM_UI_LEARNING_EVOLUTION_MAX_AGE_DAYS","180")))
