"""Configuration for audit trail (issue #97). Stdlib only."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AuditTrailConfig:
    store_path: str = "data/audit_trail.jsonl"
    retention_days: int = 365
    declaration_max_age_days: int = 180

    @classmethod
    def from_env(cls) -> "AuditTrailConfig":
        return cls(
            store_path=os.environ.get("LLM_AUDIT_STORE", cls.store_path),
            retention_days=int(os.environ.get(
                "LLM_AUDIT_RETENTION_DAYS", cls.retention_days)),
            declaration_max_age_days=int(os.environ.get(
                "LLM_AUDIT_MAX_AGE_DAYS", cls.declaration_max_age_days)),
        )
