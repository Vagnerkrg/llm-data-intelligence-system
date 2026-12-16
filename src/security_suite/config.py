"""Configuration for the security test suite gate (issue #99)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class SecuritySuiteConfig:
    store_path: str = "data/security_suite_declarations.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "SecuritySuiteConfig":
        return cls(
            store_path=os.environ.get("LLM_SECURITY_SUITE_STORE",
                                      cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_SECURITY_SUITE_MAX_AGE_DAYS",
                cls.declaration_max_age_days)),
        )
