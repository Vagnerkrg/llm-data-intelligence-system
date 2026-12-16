"""Configuration. Savings are never invented: only declared baselines and
declared post-change measurements may produce a realized-saving number."""
from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass(frozen=True)
class CostOptimizationConfig:
    store_path: str = "data/cost_optimization_audit.jsonl"
    max_exception_days: int = 90
    verification_window_days: int = 30
    approval_required_environments: tuple = ("production",)
    def __post_init__(self):
        if self.max_exception_days <= 0 or self.verification_window_days <= 0:
            raise ValueError("day limits must be positive")
    @classmethod
    def from_env(cls):
        envs = os.getenv("LLM_COSTOPT_APPROVAL_ENVS")
        return cls(
            store_path=os.getenv("LLM_COSTOPT_STORE_PATH", cls.store_path),
            max_exception_days=int(os.getenv("LLM_COSTOPT_MAX_EXCEPTION_DAYS", cls.max_exception_days)),
            verification_window_days=int(os.getenv("LLM_COSTOPT_VERIFICATION_DAYS", cls.verification_window_days)),
            approval_required_environments=tuple(e.strip() for e in envs.split(",") if e.strip()) if envs else cls.approval_required_environments,
        )
