"""Configuration for config-security platform (issue #95). Stdlib only."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class ConfigSecurityConfig:
    store_path: str = "data/config_security.jsonl"
    declaration_max_age_days: int = 180
    min_secret_length: int = 16

    @classmethod
    def from_env(cls) -> "ConfigSecurityConfig":
        return cls(
            store_path=os.environ.get(
                "LLM_CONFIG_SECURITY_STORE", cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_CONFIG_SECURITY_MAX_AGE_DAYS",
                cls.declaration_max_age_days)),
            min_secret_length=int(os.environ.get(
                "LLM_CONFIG_SECURITY_MIN_SECRET_LENGTH",
                cls.min_secret_length)),
        )
