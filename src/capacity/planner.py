"""Capacity planner (V1.32 #150).

Required capacity is arithmetic over *declared* numbers only:
demand (measured or forecast) divided by the declared per-instance
throughput at the target utilization, plus the headroom target.
Without a declared per-instance throughput the answer is
"insufficient data" — the planner never guesses instance capacity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from src.capacity.config import CapacityConfig


@dataclass(frozen=True)
class CapacityPlan:
    status: str  # "ok" | "insufficient_data"
    demand_rpm: float | None = None
    required_instances: int | None = None
    available_instances: int | None = None
    headroom_ratio: float | None = None
    utilization_ratio: float | None = None
    at_maximum: bool = False
    at_minimum: bool = False
    monthly_cost_current: float = 0.0
    monthly_cost_required: float | None = None
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "demand_rpm": self.demand_rpm,
            "required_instances": self.required_instances,
            "available_instances": self.available_instances,
            "headroom_ratio": self.headroom_ratio,
            "utilization_ratio": self.utilization_ratio,
            "at_maximum": self.at_maximum,
            "at_minimum": self.at_minimum,
            "monthly_cost_current": self.monthly_cost_current,
            "monthly_cost_required": self.monthly_cost_required,
            "reason": self.reason,
        }


def plan_capacity(
    config: CapacityConfig,
    demand_rpm: float | None,
    current_instances: int | None = None,
) -> CapacityPlan:
    """Plan instances for ``demand_rpm`` requests/minute."""
    available = config.clamp_instances(
        config.current_instances if current_instances is None else current_instances
    )
    base = {
        "available_instances": available,
        "at_maximum": available >= config.max_instances,
        "at_minimum": available <= config.min_instances,
        "monthly_cost_current": config.monthly_cost(available),
    }
    if demand_rpm is None:
        return CapacityPlan(
            status="insufficient_data",
            reason="demand not measured",
            **base,
        )
    per_instance = config.requests_per_minute_per_instance
    if not per_instance:
        return CapacityPlan(
            status="insufficient_data",
            demand_rpm=demand_rpm,
            reason=(
                "per-instance throughput not declared "
                "(LLM_CAP_REQUESTS_PER_MINUTE_PER_INSTANCE)"
            ),
            **base,
        )
    effective = per_instance * config.target_utilization
    raw_required = demand_rpm * (1 + config.headroom_target) / effective
    required = config.clamp_instances(max(1, math.ceil(raw_required)))
    capacity_rpm = available * per_instance
    utilization = demand_rpm / capacity_rpm if capacity_rpm > 0 else None
    headroom = (
        (capacity_rpm - demand_rpm) / capacity_rpm if capacity_rpm > 0 else None
    )
    return CapacityPlan(
        status="ok",
        demand_rpm=demand_rpm,
        required_instances=required,
        headroom_ratio=headroom,
        utilization_ratio=utilization,
        monthly_cost_required=config.monthly_cost(required),
        reason="demand / declared per-instance throughput at target utilization",
        **base,
    )
