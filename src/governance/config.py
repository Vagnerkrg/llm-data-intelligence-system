"""Configuration for governance (issue #98). Stdlib only."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class GovernanceConfig:
    store_path: str = "data/governance_decisions.jsonl"
    declaration_max_age_days: int = 180
    receipt_ttl_seconds: int = 300

    @classmethod
    def from_env(cls) -> "GovernanceConfig":
        return cls(
            store_path=os.environ.get("LLM_GOVERNANCE_STORE",
                                      cls.store_path),
            declaration_max_age_days=int(os.environ.get(
                "LLM_GOVERNANCE_MAX_AGE_DAYS",
                cls.declaration_max_age_days)),
            receipt_ttl_seconds=int(os.environ.get(
                "LLM_GOVERNANCE_RECEIPT_TTL_SECONDS",
                cls.receipt_ttl_seconds)),
        )
