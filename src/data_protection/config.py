"""Configuration for data-protection platform (issue #96). Stdlib only."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class DataProtectionConfig:
    store_path: str = "data/data_protection.jsonl"
    declaration_max_age_days: int = 180
    prompt_logging: bool = False
    response_logging: bool = False
    retention_days: int = 90

    @classmethod
    def from_env(cls) -> "DataProtectionConfig":
        def flag(name, default):
            return os.environ.get(name, str(default)).lower() in (
                "1", "true", "yes")
        return cls(
            store_path=os.environ.get(
                "LLM_DATA_PROTECTION_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_DATA_PROTECTION_MAX_AGE_DAYS",
                cls.declaration_max_age_days)),
            prompt_logging=flag("LLM_DATA_PROTECTION_LOG_PROMPTS", False),
            response_logging=flag(
                "LLM_DATA_PROTECTION_LOG_RESPONSES", False),
            retention_days=int(os.environ.get(
                "LLM_DATA_PROTECTION_RETENTION_DAYS", cls.retention_days)),
        )
