"""Capacity planning configuration (V1.32 #150).

Limits, thresholds and budgets live here, read from the environment
only — the same explicit-input style as ``src.config.runtime``
(ADR-019-001), kept in this package on purpose so unmerged V1.32
branches (#187-#191) do not conflict with it.

Design rules:

- Nothing runs at import time; :func:`load_capacity_config` takes an
  optional mapping so tests never touch ``os.environ``.
- Local-first and free: the default cost per instance-hour and the
  default monthly budget are both ``0.0``. Capacity cost is only
  ever computed from numbers the operator declared — never invented.
- Per-instance throughput has **no default**: without a declared
  ``LLM_CAP_REQUESTS_PER_MINUTE_PER_INSTANCE`` the planner answers
  "insufficient data" instead of guessing how much one instance can
  serve. The same applies to provider quotas (unset = unknown).
- Minimum and maximum capacity are explicit and always enforced by
  the scaling controller; a decision can never leave that range.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

ENV_VAR_DATA_DIR = "LLM_CAP_DATA_DIR"
ENV_VAR_MIN_INSTANCES = "LLM_CAP_MIN_INSTANCES"
ENV_VAR_MAX_INSTANCES = "LLM_CAP_MAX_INSTANCES"
ENV_VAR_CURRENT_INSTANCES = "LLM_CAP_CURRENT_INSTANCES"
ENV_VAR_RPM_PER_INSTANCE = "LLM_CAP_REQUESTS_PER_MINUTE_PER_INSTANCE"
ENV_VAR_TARGET_UTILIZATION = "LLM_CAP_TARGET_UTILIZATION"
ENV_VAR_HEADROOM_TARGET = "LLM_CAP_HEADROOM_TARGET"
ENV_VAR_SCALE_UP_THRESHOLD = "LLM_CAP_SCALE_UP_THRESHOLD"
ENV_VAR_SCALE_DOWN_THRESHOLD = "LLM_CAP_SCALE_DOWN_THRESHOLD"
ENV_VAR_COOLDOWN_SECONDS = "LLM_CAP_COOLDOWN_SECONDS"
ENV_VAR_MAX_SCALE_STEP = "LLM_CAP_MAX_SCALE_STEP"
ENV_VAR_MAX_DECISIONS_PER_HOUR = "LLM_CAP_MAX_DECISIONS_PER_HOUR"
ENV_VAR_COST_PER_INSTANCE_HOUR = "LLM_CAP_COST_PER_INSTANCE_HOUR"
ENV_VAR_MONTHLY_BUDGET = "LLM_CAP_MONTHLY_BUDGET"
ENV_VAR_SLO_LATENCY_P95_MS = "LLM_CAP_SLO_LATENCY_P95_MS"
ENV_VAR_PROVIDER_RPM_QUOTA = "LLM_CAP_PROVIDER_RPM_QUOTA"
ENV_VAR_PROVIDER_TPM_QUOTA = "LLM_CAP_PROVIDER_TPM_QUOTA"
ENV_VAR_RETENTION_DAYS = "LLM_CAP_RETENTION_DAYS"

DEFAULT_DATA_DIR = "data/capacity"
DEFAULT_MIN_INSTANCES = 1
DEFAULT_MAX_INSTANCES = 4
DEFAULT_CURRENT_INSTANCES = 1
DEFAULT_TARGET_UTILIZATION = 0.70
DEFAULT_HEADROOM_TARGET = 0.30
DEFAULT_SCALE_UP_THRESHOLD = 0.80
DEFAULT_SCALE_DOWN_THRESHOLD = 0.35
DEFAULT_COOLDOWN_SECONDS = 300
DEFAULT_MAX_SCALE_STEP = 1
DEFAULT_MAX_DECISIONS_PER_HOUR = 6
DEFAULT_SLO_LATENCY_P95_MS = 2000.0
DEFAULT_RETENTION_DAYS = 90


@dataclass(frozen=True)
class CapacityConfig:
    """Validated snapshot of the capacity planning configuration."""

    data_dir: str = DEFAULT_DATA_DIR
    min_instances: int = DEFAULT_MIN_INSTANCES
    max_instances: int = DEFAULT_MAX_INSTANCES
    current_instances: int = DEFAULT_CURRENT_INSTANCES
    requests_per_minute_per_instance: float | None = None
    target_utilization: float = DEFAULT_TARGET_UTILIZATION
    headroom_target: float = DEFAULT_HEADROOM_TARGET
    scale_up_threshold: float = DEFAULT_SCALE_UP_THRESHOLD
    scale_down_threshold: float = DEFAULT_SCALE_DOWN_THRESHOLD
    cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS
    max_scale_step: int = DEFAULT_MAX_SCALE_STEP
    max_decisions_per_hour: int = DEFAULT_MAX_DECISIONS_PER_HOUR
    cost_per_instance_hour: float = 0.0
    monthly_budget: float = 0.0
    slo_latency_p95_ms: float = DEFAULT_SLO_LATENCY_P95_MS
    provider_rpm_quota: float | None = None
    provider_tpm_quota: float | None = None
    retention_days: int = DEFAULT_RETENTION_DAYS

    def clamp_instances(self, instances: int) -> int:
        """Clamp an instance count into the explicit [min, max] range."""
        return max(self.min_instances, min(self.max_instances, instances))

    def monthly_cost(self, instances: int) -> float:
        """Declared monthly cost for ``instances`` (0.0 when local/free)."""
        return instances * self.cost_per_instance_hour * 24 * 30

    def to_dict(self) -> dict:
        return {
            "data_dir": self.data_dir,
            "min_instances": self.min_instances,
            "max_instances": self.max_instances,
            "current_instances": self.current_instances,
            "requests_per_minute_per_instance": (
                self.requests_per_minute_per_instance
            ),
            "target_utilization": self.target_utilization,
            "headroom_target": self.headroom_target,
            "scale_up_threshold": self.scale_up_threshold,
            "scale_down_threshold": self.scale_down_threshold,
            "cooldown_seconds": self.cooldown_seconds,
            "max_scale_step": self.max_scale_step,
            "max_decisions_per_hour": self.max_decisions_per_hour,
            "cost_per_instance_hour": self.cost_per_instance_hour,
            "monthly_budget": self.monthly_budget,
            "slo_latency_p95_ms": self.slo_latency_p95_ms,
            "provider_rpm_quota": self.provider_rpm_quota,
            "provider_tpm_quota": self.provider_tpm_quota,
            "retention_days": self.retention_days,
        }


def _int(env: Mapping, name: str, default: int) -> int:
    try:
        return int(env[name])
    except (KeyError, TypeError, ValueError):
        return default


def _float(env: Mapping, name: str, default: float) -> float:
    try:
        return float(env[name])
    except (KeyError, TypeError, ValueError):
        return default


def _optional_float(env: Mapping, name: str) -> float | None:
    raw = env.get(name)
    if raw is None or str(raw).strip() == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def load_capacity_config(env: Mapping | None = None) -> CapacityConfig:
    """Build a config from ``env`` (defaults to ``os.environ``)."""
    source = os.environ if env is None else env
    min_instances = max(1, _int(source, ENV_VAR_MIN_INSTANCES, DEFAULT_MIN_INSTANCES))
    max_instances = max(
        min_instances, _int(source, ENV_VAR_MAX_INSTANCES, DEFAULT_MAX_INSTANCES)
    )
    current = _int(source, ENV_VAR_CURRENT_INSTANCES, DEFAULT_CURRENT_INSTANCES)
    current = max(min_instances, min(max_instances, current))
    scale_up = _float(source, ENV_VAR_SCALE_UP_THRESHOLD, DEFAULT_SCALE_UP_THRESHOLD)
    scale_down = _float(
        source, ENV_VAR_SCALE_DOWN_THRESHOLD, DEFAULT_SCALE_DOWN_THRESHOLD
    )
    # Hysteresis is structural: the down threshold must sit strictly
    # below the up threshold, otherwise scaling would flap.
    if not 0 < scale_down < scale_up <= 1:
        scale_up, scale_down = (
            DEFAULT_SCALE_UP_THRESHOLD,
            DEFAULT_SCALE_DOWN_THRESHOLD,
        )
    target = _float(source, ENV_VAR_TARGET_UTILIZATION, DEFAULT_TARGET_UTILIZATION)
    if not 0 < target <= 1:
        target = DEFAULT_TARGET_UTILIZATION
    return CapacityConfig(
        data_dir=str(source.get(ENV_VAR_DATA_DIR) or DEFAULT_DATA_DIR),
        min_instances=min_instances,
        max_instances=max_instances,
        current_instances=current,
        requests_per_minute_per_instance=_optional_float(
            source, ENV_VAR_RPM_PER_INSTANCE
        ),
        target_utilization=target,
        headroom_target=max(
            0.0, _float(source, ENV_VAR_HEADROOM_TARGET, DEFAULT_HEADROOM_TARGET)
        ),
        scale_up_threshold=scale_up,
        scale_down_threshold=scale_down,
        cooldown_seconds=max(
            0, _int(source, ENV_VAR_COOLDOWN_SECONDS, DEFAULT_COOLDOWN_SECONDS)
        ),
        max_scale_step=max(
            1, _int(source, ENV_VAR_MAX_SCALE_STEP, DEFAULT_MAX_SCALE_STEP)
        ),
        max_decisions_per_hour=max(
            1,
            _int(
                source,
                ENV_VAR_MAX_DECISIONS_PER_HOUR,
                DEFAULT_MAX_DECISIONS_PER_HOUR,
            ),
        ),
        cost_per_instance_hour=max(
            0.0, _float(source, ENV_VAR_COST_PER_INSTANCE_HOUR, 0.0)
        ),
        monthly_budget=max(0.0, _float(source, ENV_VAR_MONTHLY_BUDGET, 0.0)),
        slo_latency_p95_ms=max(
            1.0, _float(source, ENV_VAR_SLO_LATENCY_P95_MS, DEFAULT_SLO_LATENCY_P95_MS)
        ),
        provider_rpm_quota=_optional_float(source, ENV_VAR_PROVIDER_RPM_QUOTA),
        provider_tpm_quota=_optional_float(source, ENV_VAR_PROVIDER_TPM_QUOTA),
        retention_days=max(
            1, _int(source, ENV_VAR_RETENTION_DAYS, DEFAULT_RETENTION_DAYS)
        ),
    )


def validate_capacity_config(config: CapacityConfig) -> list[str]:
    """Return configuration problems (empty list = valid)."""
    problems: list[str] = []
    if config.min_instances < 1:
        problems.append("min_instances must be at least 1")
    if config.max_instances < config.min_instances:
        problems.append("max_instances must be >= min_instances")
    if not config.min_instances <= config.current_instances <= config.max_instances:
        problems.append("current_instances outside [min, max]")
    if not 0 < config.scale_down_threshold < config.scale_up_threshold <= 1:
        problems.append("scale thresholds must satisfy 0 < down < up <= 1")
    if config.monthly_budget > 0 and config.cost_per_instance_hour == 0:
        problems.append(
            "monthly_budget set but cost_per_instance_hour is 0.0: "
            "cost protection cannot be evaluated"
        )
    return problems
