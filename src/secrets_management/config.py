"""Policy knobs for secrets management (issue #121). No values here."""
from __future__ import annotations
import os
from dataclasses import dataclass

ENVIRONMENTS = ("development", "testing", "staging", "production")
STRICT_ENVIRONMENTS = ("staging", "production")
SOURCE_KINDS = ("secret_store", "ci_secret", "env_file", "mounted_file")
CRITICALITIES = ("low", "medium", "high", "critical")

@dataclass(frozen=True)
class SecretsConfig:
    store_path: str = "data/secrets_management_audit.jsonl"
    # Warn this many days before a rotation/expiry deadline.
    warn_days: float = 30.0
    # Inventory declarations older than this no longer prove freshness.
    max_inventory_age_days: float = 90.0
    # Hard ceiling for a declared rotation interval on critical secrets.
    max_critical_rotation_days: float = 90.0

    def __post_init__(self):
        for name in ("warn_days", "max_inventory_age_days",
                     "max_critical_rotation_days"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")

    @classmethod
    def from_env(cls):
        return cls(
            store_path=os.getenv("LLM_SECRETS_STORE_PATH", cls.store_path),
            warn_days=float(os.getenv("LLM_SECRETS_WARN_DAYS", cls.warn_days)),
            max_inventory_age_days=float(os.getenv(
                "LLM_SECRETS_MAX_INVENTORY_AGE_DAYS",
                cls.max_inventory_age_days)),
            max_critical_rotation_days=float(os.getenv(
                "LLM_SECRETS_MAX_CRITICAL_ROTATION_DAYS",
                cls.max_critical_rotation_days)),
        )
