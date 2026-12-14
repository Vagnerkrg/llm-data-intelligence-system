"""Configuration for IaC governance (issue #131). Stdlib only, cost 0.0."""
from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass(frozen=True)
class IacGovernanceConfig:
    store_path: str = ""
    evidence_max_age_days: int = 90
    drift_max_age_days: int = 7

    @classmethod
    def from_env(cls):
        return cls(
            store_path=os.environ.get("LLM_IAC_STORE_PATH", ""),
            evidence_max_age_days=int(os.environ.get("LLM_IAC_EVIDENCE_MAX_AGE_DAYS", "90")),
            drift_max_age_days=int(os.environ.get("LLM_IAC_DRIFT_MAX_AGE_DAYS", "7")),
        )
