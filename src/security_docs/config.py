"""Configuration for the security documentation gate (issue #100)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class SecurityDocsConfig:
    store_path: str = "data/security_docs_declarations.jsonl"
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "SecurityDocsConfig":
        return cls(
            store_path=os.environ.get("LLM_SECURITY_DOCS_STORE",
                                      cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_SECURITY_DOCS_MAX_AGE_DAYS",
                cls.declaration_max_age_days)),
        )
