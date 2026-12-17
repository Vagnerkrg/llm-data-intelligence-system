"""Config for the Cognitive Trace Visualization gate (#107)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiTraceConfig:
    store_path: str = "data/ui_trace.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiTraceConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_UI_TRACE_STORE", "data/ui_trace.jsonl"),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_TRACE_MAX_AGE_DAYS", "180")),
        )
