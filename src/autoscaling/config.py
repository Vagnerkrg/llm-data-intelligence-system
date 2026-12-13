"""Autoscaling configuration (V1.32 #160).

Provider-neutral, local-first and recommendation-only: this package
never calls a cloud API. Limits are explicit per pool (api/worker)
and per environment; costs default to 0.0 and are only computed
from operator-declared numbers.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping

ENVIRONMENTS = ("development", "testing", "staging", "production")
POOLS = ("api", "worker")

# Environment ceilings: production may scale widest, dev/testing stay
# tiny so a local run can never recommend a fleet.
_ENV_MAX = {"development": 2, "testing": 2, "staging": 4, "production": 8}


@dataclass(frozen=True)
class PoolLimits:
    min_instances: int = 1
    max_instances: int = 4
    current_instances: int = 1

    def clamp(self, n: int) -> int:
        return max(self.min_instances, min(self.max_instances, n))


@dataclass(frozen=True)
class AutoscalingConfig:
    environment: str = "development"
    data_dir: str = "data/autoscaling"
    pools: Mapping = field(default_factory=lambda: {
        "api": PoolLimits(), "worker": PoolLimits()})
    cpu_scale_up_percent: float = 75.0
    cpu_scale_down_percent: float = 35.0
    memory_scale_up_percent: float = 80.0
    memory_scale_down_percent: float = 40.0
    queue_depth_per_worker_target: float = 10.0
    queue_saturation_depth: float = 100.0
    latency_p95_target_ms: float = 2000.0
    cooldown_seconds: int = 300
    scale_down_cooldown_seconds: int = 600
    max_scale_step: int = 1
    max_decisions_per_hour: int = 6
    cost_per_instance_hour: float = 0.0
    monthly_budget: float = 0.0
    budget_alert_fraction: float = 0.8
    retention_days: int = 90

    def pool_limits(self, pool: str) -> PoolLimits:
        if pool not in POOLS:
            raise ValueError(f"unknown pool: {pool}")
        limits = self.pools[pool]
        ceiling = _ENV_MAX[self.environment]
        return PoolLimits(
            min_instances=limits.min_instances,
            max_instances=min(limits.max_instances, ceiling),
            current_instances=limits.current_instances)

    def monthly_cost(self, instances: int) -> float:
        return instances * self.cost_per_instance_hour * 24 * 30

    def to_dict(self) -> dict:
        return {
            "environment": self.environment,
            "data_dir": self.data_dir,
            "pools": {p: {"min_instances": self.pool_limits(p).min_instances,
                          "max_instances": self.pool_limits(p).max_instances,
                          "current_instances":
                              self.pool_limits(p).current_instances}
                      for p in POOLS},
            "cpu_scale_up_percent": self.cpu_scale_up_percent,
            "cpu_scale_down_percent": self.cpu_scale_down_percent,
            "memory_scale_up_percent": self.memory_scale_up_percent,
            "memory_scale_down_percent": self.memory_scale_down_percent,
            "queue_depth_per_worker_target":
                self.queue_depth_per_worker_target,
            "queue_saturation_depth": self.queue_saturation_depth,
            "latency_p95_target_ms": self.latency_p95_target_ms,
            "cooldown_seconds": self.cooldown_seconds,
            "scale_down_cooldown_seconds": self.scale_down_cooldown_seconds,
            "max_scale_step": self.max_scale_step,
            "max_decisions_per_hour": self.max_decisions_per_hour,
            "cost_per_instance_hour": self.cost_per_instance_hour,
            "monthly_budget": self.monthly_budget,
            "budget_alert_fraction": self.budget_alert_fraction,
            "retention_days": self.retention_days,
            "deployment_compatibility": {
                "rolling": True, "blue_green": True, "canary": True},
        }


def _int(env, name, default):
    try:
        return int(env[name])
    except (KeyError, TypeError, ValueError):
        return default


def _float(env, name, default):
    try:
        return float(env[name])
    except (KeyError, TypeError, ValueError):
        return default


def load_autoscaling_config(env: Mapping | None = None) -> AutoscalingConfig:
    env = os.environ if env is None else env
    environment = str(env.get("LLM_AS_ENVIRONMENT", "development")).lower()
    if environment not in ENVIRONMENTS:
        environment = "development"
    pools = {}
    for pool in POOLS:
        prefix = f"LLM_AS_{pool.upper()}_"
        pools[pool] = PoolLimits(
            min_instances=max(0, _int(env, prefix + "MIN_INSTANCES", 1)),
            max_instances=max(1, _int(env, prefix + "MAX_INSTANCES", 4)),
            current_instances=max(
                0, _int(env, prefix + "CURRENT_INSTANCES", 1)))
    cfg = AutoscalingConfig(
        environment=environment,
        data_dir=str(env.get("LLM_AS_DATA_DIR", "data/autoscaling")),
        pools=pools,
        cpu_scale_up_percent=_float(env, "LLM_AS_CPU_SCALE_UP", 75.0),
        cpu_scale_down_percent=_float(env, "LLM_AS_CPU_SCALE_DOWN", 35.0),
        memory_scale_up_percent=_float(env, "LLM_AS_MEMORY_SCALE_UP", 80.0),
        memory_scale_down_percent=_float(
            env, "LLM_AS_MEMORY_SCALE_DOWN", 40.0),
        queue_depth_per_worker_target=_float(
            env, "LLM_AS_QUEUE_PER_WORKER_TARGET", 10.0),
        queue_saturation_depth=_float(
            env, "LLM_AS_QUEUE_SATURATION_DEPTH", 100.0),
        latency_p95_target_ms=_float(env, "LLM_AS_LATENCY_P95_MS", 2000.0),
        cooldown_seconds=_int(env, "LLM_AS_COOLDOWN_SECONDS", 300),
        scale_down_cooldown_seconds=_int(
            env, "LLM_AS_SCALE_DOWN_COOLDOWN_SECONDS", 600),
        max_scale_step=max(1, _int(env, "LLM_AS_MAX_SCALE_STEP", 1)),
        max_decisions_per_hour=max(
            1, _int(env, "LLM_AS_MAX_DECISIONS_PER_HOUR", 6)),
        cost_per_instance_hour=_float(env, "LLM_AS_COST_PER_HOUR", 0.0),
        monthly_budget=_float(env, "LLM_AS_MONTHLY_BUDGET", 0.0),
        budget_alert_fraction=_float(env, "LLM_AS_BUDGET_ALERT_FRACTION", 0.8),
        retention_days=_int(env, "LLM_AS_RETENTION_DAYS", 90),
    )
    if cfg.cpu_scale_down_percent >= cfg.cpu_scale_up_percent:
        raise ValueError("cpu scale-down threshold must be below scale-up")
    if cfg.memory_scale_down_percent >= cfg.memory_scale_up_percent:
        raise ValueError("memory scale-down threshold must be below scale-up")
    return cfg
