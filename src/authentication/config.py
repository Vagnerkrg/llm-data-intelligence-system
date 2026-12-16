from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AuthenticationConfig:
    store_path: str = ""
    context_ttl_hours: float = 12.0
    failure_status: int = 401  # generic; never reveals which check failed

    @classmethod
    def from_env(cls) -> "AuthenticationConfig":
        return cls(
            store_path=os.getenv("LLM_AUTH_BASELINE_STORE", ""),
            context_ttl_hours=float(
                os.getenv("LLM_AUTH_BASELINE_CONTEXT_TTL_HOURS", "12")),
        )
