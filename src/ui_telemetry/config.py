"""Configuration for the UI performance & telemetry gate (issue #115)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class UiTelemetryConfig:
    store_path: str = "data/ui_telemetry_declarations.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "UiTelemetryConfig":
        return cls(
            store_path=os.environ.get("LLM_UI_TELEMETRY_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_UI_TELEMETRY_MAX_AGE_DAYS", cls.declaration_max_age_days)),
        )
