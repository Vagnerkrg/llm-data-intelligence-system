from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass(frozen=True)
class SecurityArchitectureConfig:
    store_path: str = ""
    review_max_age_days: int = 180
    @classmethod
    def from_env(cls):
        return cls(store_path=os.getenv("LLM_SECURITY_ARCH_STORE", ""),
                   review_max_age_days=int(os.getenv("LLM_SECURITY_ARCH_REVIEW_MAX_AGE_DAYS", "180")))
