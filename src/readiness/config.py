"""Production readiness configuration (V1.32 #163).

Readiness is evidence-based: a check without fresh evidence is
"unknown", never assumed ready. Thresholds are operator-declared;
nothing here calls a cloud API or invents a validation result.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

ENVIRONMENTS = ("development", "testing", "staging", "production")
CATEGORIES = ("configuration", "security", "data", "observability",
              "performance", "resilience", "deployment", "operations")
SEVERITIES = ("blocker", "major", "minor")


@dataclass(frozen=True)
class ReadinessConfig:
    environment: str = "development"
    data_dir: str = "data/readiness"
    evidence_max_age_days: float = 30.0
    # Minimum fraction of checks with fresh evidence to call a
    # verdict conclusive; below it the verdict is insufficient data.
    min_coverage: float = 0.8
    # Production gate: every blocker must pass. Staging may pass
    # with majors open, but never with a failing/unknown blocker.
    staging_allow_open_majors: bool = True
    waiver_requires_approval: bool = True
    retention_days: int = 365

    def to_dict(self) -> dict:
        return {
            "environment": self.environment,
            "data_dir": self.data_dir,
            "evidence_max_age_days": self.evidence_max_age_days,
            "min_coverage": self.min_coverage,
            "staging_allow_open_majors": self.staging_allow_open_majors,
            "waiver_requires_approval": self.waiver_requires_approval,
            "retention_days": self.retention_days,
            "cost": 0.0,
        }

    @classmethod
    def from_env(cls, env: Mapping | None = None) -> "ReadinessConfig":
        env = os.environ if env is None else env
        def f(key, default):
            try:
                return float(env.get(key, default))
            except (TypeError, ValueError):
                return default
        return cls(
            environment=env.get("LLM_READINESS_ENVIRONMENT", "development"),
            data_dir=env.get("LLM_READINESS_DATA_DIR", "data/readiness"),
            evidence_max_age_days=f("LLM_READINESS_EVIDENCE_MAX_AGE_DAYS", 30.0),
            min_coverage=f("LLM_READINESS_MIN_COVERAGE", 0.8),
        )
