"""Capacity alerts (V1.32 #150).

Alert rules over one sample plus its plan/forecast. A rule whose
input was not measured simply does not fire — absence of data is
reported by the dashboard, never converted into a fake alert.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.capacity.config import CapacityConfig
from src.capacity.forecast import Forecast
from src.capacity.planner import CapacityPlan
from src.capacity.telemetry import CapacitySample, utilization

SEVERITIES = ("warning", "high", "critical")


@dataclass(frozen=True)
class CapacityAlert:
    rule: str
    severity: str
    message: str
    value: float | None = None

    def to_dict(self) -> dict:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "message": self.message,
            "value": self.value,
        }


def evaluate_alerts(
    config: CapacityConfig,
    sample: CapacitySample,
    plan: CapacityPlan | None = None,
    forecast: Forecast | None = None,
    scaling_failed: bool = False,
) -> list[CapacityAlert]:
    alerts: list[CapacityAlert] = []
    util = utilization(sample)
    if util is not None:
        if util >= 0.95:
            alerts.append(CapacityAlert(
                "capacity_saturation", "critical",
                f"resource utilization {util:.0%} at saturation", util))
        elif util >= 0.85:
            alerts.append(CapacityAlert(
                "capacity_critical", "critical",
                f"resource utilization {util:.0%} critical", util))
        elif util >= config.scale_up_threshold:
            alerts.append(CapacityAlert(
                "capacity_high", "high",
                f"resource utilization {util:.0%} above scale-up threshold",
                util))
        elif util >= 0.65:
            alerts.append(CapacityAlert(
                "capacity_warning", "warning",
                f"resource utilization {util:.0%} rising", util))
    if plan is not None and plan.status == "ok":
        if plan.at_maximum and (plan.required_instances or 0) >= config.max_instances:
            alerts.append(CapacityAlert(
                "maximum_capacity_reached", "high",
                "required capacity at the explicit maximum",
                float(config.max_instances)))
        if plan.headroom_ratio is not None and plan.headroom_ratio < 0:
            alerts.append(CapacityAlert(
                "capacity_saturation", "critical",
                "demand exceeds available capacity", plan.headroom_ratio))
        elif (
            plan.headroom_ratio is not None
            and plan.headroom_ratio < config.headroom_target / 2
        ):
            alerts.append(CapacityAlert(
                "capacity_warning", "warning",
                f"headroom {plan.headroom_ratio:.0%} below target",
                plan.headroom_ratio))
    if forecast is not None and forecast.unexpected_growth:
        alerts.append(CapacityAlert(
            "unexpected_growth", "high",
            f"{forecast.metric} grew {forecast.growth_ratio:.1f}x vs baseline",
            forecast.growth_ratio))
    if sample.storage_used_percent is not None:
        if sample.storage_used_percent >= 90:
            alerts.append(CapacityAlert(
                "storage_critical", "critical",
                f"storage {sample.storage_used_percent:.0f}% used",
                sample.storage_used_percent))
        elif sample.storage_used_percent >= 75:
            alerts.append(CapacityAlert(
                "storage_warning", "warning",
                f"storage {sample.storage_used_percent:.0f}% used",
                sample.storage_used_percent))
    if scaling_failed:
        alerts.append(CapacityAlert(
            "scaling_failure", "critical",
            "a scaling decision could not be applied", None))
    return alerts
