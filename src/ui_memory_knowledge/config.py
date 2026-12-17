"""Config for the Memory & Knowledge Views gate (#108)."""
from __future__ import annotations
import os
from dataclasses import dataclass
@dataclass(frozen=True)
class UiMemoryKnowledgeConfig:
    store_path: str = "data/ui_memory_knowledge.jsonl"
    declaration_max_age_days: int = 180
    @classmethod
    def from_env(cls):
        return cls(store_path=os.environ.get("LLM_UI_MEMORY_KNOWLEDGE_STORE","data/ui_memory_knowledge.jsonl"),declaration_max_age_days=int(os.environ.get("LLM_UI_MEMORY_KNOWLEDGE_MAX_AGE_DAYS","180")))
