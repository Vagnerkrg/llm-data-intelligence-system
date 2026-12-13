"""Business continuity configuration (V1.32 #161), env-driven."""
from __future__ import annotations

import os
from dataclasses import dataclass

# Incident severities, worst first. Activation criteria reference these.
SEVERITIES = ("critical", "major", "minor")

# Communication audiences for incident updates.
AUDIENCES = ("internal", "customers", "public")

# Default critical functions of the product, used when none are declared.
# Declared by the operator via LLM_BC_FUNCTIONS (comma-separated);
# impact levels are never assumed -- see bia.analyse_impact.
DEFAULT_FUNCTIONS = ("ask", "ingestion", "auth", "health")


@dataclass
class BusinessContinuityConfig:
    environment: str = "development"
    data_dir: str = "data/bc"
    functions: tuple = DEFAULT_FUNCTIONS
    # Minutes without a critical function before BC activation is
    # recommended. None = not declared -> "insufficient data".
    activation_threshold_minutes: float | None = None
    # Minutes between incident updates. None = not declared.
    update_interval_minutes: float | None = None

    @classmethod
    def from_env(cls) -> "BusinessContinuityConfig":
        def _float(name):
            raw = os.environ.get(name, "").strip()
            try:
                return float(raw) if raw else None
            except ValueError:
                return None

        raw_functions = os.environ.get("LLM_BC_FUNCTIONS", "")
        functions = tuple(
            f.strip() for f in raw_functions.split(",") if f.strip()
        ) or DEFAULT_FUNCTIONS
        return cls(
            environment=os.environ.get("LLM_BC_ENVIRONMENT", "development"),
            data_dir=os.environ.get("LLM_BC_DATA_DIR", "data/bc"),
            functions=functions,
            activation_threshold_minutes=_float(
                "LLM_BC_ACTIVATION_THRESHOLD_MINUTES"),
            update_interval_minutes=_float("LLM_BC_UPDATE_INTERVAL_MINUTES"),
        )
