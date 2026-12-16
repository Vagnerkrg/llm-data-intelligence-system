"""Configuration for declared security posture validation (issue #148).

This layer evaluates *declared* technical posture snapshots only. It
never scans a network, cloud account, container registry or dependency
index, never reads a secret value, and never claims absolute security.
Missing or stale declarations are reported as "insufficient data".
Compliance/audit governance lives in issue #139 and is not duplicated.
"""
from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass(frozen=True)
class SecurityPostureConfig:
    store_path: str = "data/security_posture_audit.jsonl"
    max_snapshot_age_hours: float = 72.0
    min_category_coverage_ratio: float = 0.8
    max_exception_days: float = 90.0
    stale_access_key_days: int = 90
    block_high_in_production: bool = True
    def __post_init__(self):
        if self.max_snapshot_age_hours <= 0: raise ValueError("snapshot age must be positive")
        if not 0 < self.min_category_coverage_ratio <= 1: raise ValueError("coverage ratio in (0,1]")
        if self.max_exception_days <= 0: raise ValueError("exception days must be positive")
        if self.stale_access_key_days < 1: raise ValueError("stale key days must be positive")
    @classmethod
    def from_env(cls):
        return cls(
            store_path=os.getenv("LLM_SECURITY_POSTURE_STORE_PATH", cls.store_path),
            max_snapshot_age_hours=float(os.getenv("LLM_SECURITY_POSTURE_MAX_SNAPSHOT_AGE_HOURS", cls.max_snapshot_age_hours)),
            min_category_coverage_ratio=float(os.getenv("LLM_SECURITY_POSTURE_MIN_CATEGORY_COVERAGE", cls.min_category_coverage_ratio)),
            max_exception_days=float(os.getenv("LLM_SECURITY_POSTURE_MAX_EXCEPTION_DAYS", cls.max_exception_days)))
