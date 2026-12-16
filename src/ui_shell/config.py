"""Config for the UI Application Shell gate (issue #102)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiShellConfig:
    store_path: str = "data/ui_shell.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiShellConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_UI_SHELL_STORE", "data/ui_shell.jsonl"),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_SHELL_MAX_AGE_DAYS", "180")),
        )
