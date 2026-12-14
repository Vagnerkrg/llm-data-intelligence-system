"""Final integration / release configuration (V1.32 #164).

The release gate is evidence-based and honest: a module without
fresh evidence is "unknown", never assumed integrated, and the
release is READY only when every critical module passes with
evidence and no blocker is open. Nothing here deploys, tags or
publishes anything; it only evaluates declared evidence.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

# Declared delivery state of a V1.32 module. These are operator
# declarations, not measurements: the gate still requires evidence.
MODULE_STATES = ("merged", "in_pr", "in_staging", "not_started")
# Checklist every module must evidence before the release gate.
CHECKLIST = ("implemented", "tests_passing", "ci_green", "merged",
             "docs_updated")
EVIDENCE_STATUSES = ("pass", "fail")


@dataclass(frozen=True)
class ReleaseConfig:
    version: str = "1.32.0"
    data_dir: str = "data/release"
    evidence_max_age_days: float = 30.0
    # Minimum fraction of checklist items with fresh evidence for a
    # conclusive verdict; below it the verdict is insufficient data
    # (which still means NOT READY).
    min_coverage: float = 0.8
    retention_days: int = 365

    def to_dict(self) -> dict:
        return {"version": self.version, "data_dir": self.data_dir,
                "evidence_max_age_days": self.evidence_max_age_days,
                "min_coverage": self.min_coverage,
                "retention_days": self.retention_days, "cost": 0.0}

    @classmethod
    def from_env(cls, env: Mapping | None = None) -> "ReleaseConfig":
        env = os.environ if env is None else env
        def f(key, default):
            try:
                return float(env.get(key, default))
            except (TypeError, ValueError):
                return default
        return cls(
            version=env.get("LLM_RELEASE_VERSION", "1.32.0"),
            data_dir=env.get("LLM_RELEASE_DATA_DIR", "data/release"),
            evidence_max_age_days=f("LLM_RELEASE_EVIDENCE_MAX_AGE_DAYS", 30.0),
            min_coverage=f("LLM_RELEASE_MIN_COVERAGE", 0.8))
