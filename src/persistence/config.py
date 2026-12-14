"""Persistence architecture configuration (LLM_PERSIST_*), stdlib."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


def _parse_json_list(raw: str) -> list:
    try:
        value = json.loads(raw) if raw.strip() else []
    except (ValueError, TypeError):
        return []
    return value if isinstance(value, list) else []


@dataclass
class PersistenceConfig:
    environment: str = "development"
    data_dir: str = "data/persistence"
    # Declared data profiles, one per data type, e.g.:
    # [{"data_type": "execution_history", "consistency": "strong",
    #   "durability": "persistent", "critical": true,
    #   "sensitivity": "internal", "retention_days": 365,
    #   "archive_after_days": 90, "backup": true,
    #   "partitioning": {"strategy": "time", "key": "created_at"},
    #   "schema_version": "1.2.0", "append_only": true}, ...]
    profiles: list = field(default_factory=list)
    cost_monthly: float = 0.0  # local model, no paid service

    @classmethod
    def from_env(cls) -> "PersistenceConfig":
        return cls(
            environment=os.environ.get("LLM_PERSIST_ENVIRONMENT",
                                       "development"),
            data_dir=os.environ.get("LLM_PERSIST_DATA_DIR",
                                    "data/persistence"),
            profiles=_parse_json_list(
                os.environ.get("LLM_PERSIST_PROFILES", "")),
        )
