"""Configuration for the database model (LLM_DB_*).

Everything is declared, never assumed: undeclared numbers stay None
and surface as "insufficient data". No credentials are read here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _opt_float(name: str):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _opt_int(name: str):
    value = _opt_float(name)
    return int(value) if value is not None else None


@dataclass
class DatabaseConfig:
    environment: str = "development"
    data_dir: str = "data/database"
    # Declared budgets/limits; None = not declared.
    monthly_budget: float | None = None
    storage_warn_pct: float = 80.0
    connection_warn_pct: float = 80.0
    backup_max_age_hours: float | None = None
    rpo_hours: float | None = None
    rto_hours: float | None = None

    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        return cls(
            environment=os.environ.get("LLM_DB_ENVIRONMENT", "development"),
            data_dir=os.environ.get("LLM_DB_DATA_DIR", "data/database"),
            monthly_budget=_opt_float("LLM_DB_MONTHLY_BUDGET"),
            backup_max_age_hours=_opt_float("LLM_DB_BACKUP_MAX_AGE_HOURS"),
            rpo_hours=_opt_float("LLM_DB_RPO_HOURS"),
            rto_hours=_opt_float("LLM_DB_RTO_HOURS"),
        )
