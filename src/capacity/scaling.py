"""Auto-scaling decision engine (V1.32 #150).

Decisions are *recommendations with guardrails*, evaluated from
telemetry signals — this module never calls a cloud API (no paid or
managed service exists in this project; the operator or a future
adapter applies the decision). Guardrails, in order:

1. Explicit [min, max] instance range — never left.
2. Hysteresis: separate up/down thresholds (enforced in config).
3. Cooldown after every applied decision; direction flips inside
   the cooldown are blocked (anti-loop).
4. Rate limit: at most ``max_decisions_per_hour`` applied decisions.
5. Max scale step per decision (controlled scale-out/in).
6. Cost protection: a scale-out whose declared monthly cost would
   exceed the declared budget is blocked. Local/free (0.0) never
   blocks.
7. SLO protection: scale-in is blocked while p95 latency breaches
   the SLO budget.
8. Security constraint: an operator-supplied freeze flag blocks
   every change (e.g. during an incident or a security hold).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from src.capacity.config import CapacityConfig
from src.capacity.planner import CapacityPlan
from src.capacity.telemetry import CapacitySample, utilization

ACTIONS = ("scale_out", "scale_in", "scale_up", "scale_down", "hold", "blocked")


@dataclass(frozen=True)
class ScalingDecision:
    action: str
    current_instances: int
    target_instances: int
    signals: dict
    reasons: list[str]
    applied: bool = False
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "current_instances": self.current_instances,
            "target_instances": self.target_instances,
            "signals": self.signals,
            "reasons": self.reasons,
            "applied": self.applied,
            "timestamp": self.timestamp,
        }


def evaluate_signals(
    config: CapacityConfig,
    sample: CapacitySample,
    plan: CapacityPlan | None = None,
) -> dict:
    """Normalize every scaling signal to a 0-1 pressure (or None)."""
    signals: dict[str, float | None] = {}
    signals["resource"] = utilization(sample)
    if plan is not None and plan.utilization_ratio is not None:
        signals["request"] = min(1.0, plan.utilization_ratio)
    elif sample.requests_per_minute is not None and (
        config.requests_per_minute_per_instance
    ):
        capacity = (
            config.current_instances * config.requests_per_minute_per_instance
        )
        signals["request"] = min(1.0, sample.requests_per_minute / capacity)
    else:
        signals["request"] = None
    # Queue/cognitive pressure: depth relative to active work. With
    # no active executions a queue alone is still pressure.
    if sample.queue_depth is None:
        signals["queue"] = None
    else:
        active = sample.active_executions or 0.0
        signals["queue"] = min(1.0, sample.queue_depth / max(1.0, active + 1.0))
    cognitive_parts = [
        v
        for v in (sample.concurrent_agents, sample.long_running_tasks)
        if v is not None
    ]
    signals["cognitive"] = (
        min(1.0, sum(cognitive_parts) / max(1, config.max_instances * 4))
        if cognitive_parts
        else None
    )
    provider_parts: list[float] = []
    if sample.provider_requests_per_minute is not None and config.provider_rpm_quota:
        provider_parts.append(
            sample.provider_requests_per_minute / config.provider_rpm_quota
        )
    if sample.provider_tokens_per_minute is not None and config.provider_tpm_quota:
        provider_parts.append(
            sample.provider_tokens_per_minute / config.provider_tpm_quota
        )
    signals["provider"] = min(1.0, max(provider_parts)) if provider_parts else None
    return signals


class ScalingController:
    """Stateful guardrails around scaling decisions."""

    def __init__(self, config: CapacityConfig, now_fn=time.time):
        self.config = config
        self._now = now_fn
        self.current_instances = config.current_instances
        self.history: list[ScalingDecision] = []
        self._last_applied_at: float | None = None
        self._last_direction: int = 0  # +1 out, -1 in

    def _applied_last_hour(self, now: float) -> int:
        return sum(
            1 for d in self.history if d.applied and now - d.timestamp < 3600
        )

    def decide(
        self,
        sample: CapacitySample,
        plan: CapacityPlan | None = None,
        freeze: bool = False,
    ) -> ScalingDecision:
        config = self.config
        now = self._now()
        signals = evaluate_signals(config, sample, plan)
        measured = {k: v for k, v in signals.items() if v is not None}
        reasons: list[str] = []

        def finish(action: str, target: int, applied: bool = False):
            decision = ScalingDecision(
                action=action,
                current_instances=self.current_instances,
                target_instances=target,
                signals=signals,
                reasons=reasons,
                applied=applied,
                timestamp=now,
            )
            self.history.append(decision)
            if applied:
                self._last_applied_at = now
                self._last_direction = (
                    1 if target > self.current_instances else -1
                )
                self.current_instances = target
            return decision

        if freeze:
            reasons.append("security freeze active: scaling blocked")
            return finish("blocked", self.current_instances)
        if not measured:
            reasons.append("insufficient data: no scaling signal measured")
            return finish("hold", self.current_instances)

        pressure = max(measured.values())
        hottest = max(measured, key=lambda k: measured[k])
        desired = self.current_instances
        if pressure >= config.scale_up_threshold:
            desired = self.current_instances + config.max_scale_step
            reasons.append(
                f"{hottest} pressure {pressure:.2f} >= "
                f"scale-up threshold {config.scale_up_threshold:.2f}"
            )
        elif pressure <= config.scale_down_threshold and all(
            v <= config.scale_down_threshold for v in measured.values()
        ):
            desired = self.current_instances - config.max_scale_step
            reasons.append(
                f"all signals <= scale-down threshold "
                f"{config.scale_down_threshold:.2f}"
            )
        else:
            reasons.append(
                f"pressure {pressure:.2f} inside hysteresis band "
                f"({config.scale_down_threshold:.2f}, "
                f"{config.scale_up_threshold:.2f})"
            )
            return finish("hold", self.current_instances)

        desired = config.clamp_instances(desired)
        if desired == self.current_instances:
            reasons.append(
                "already at "
                + ("maximum" if desired >= config.max_instances else "minimum")
                + " capacity"
            )
            return finish("hold", desired)

        direction = 1 if desired > self.current_instances else -1
        if self._last_applied_at is not None:
            elapsed = now - self._last_applied_at
            if elapsed < config.cooldown_seconds:
                if direction != self._last_direction:
                    reasons.append("anti-loop: direction flip inside cooldown")
                else:
                    reasons.append(
                        f"cooldown: {elapsed:.0f}s < {config.cooldown_seconds}s"
                    )
                return finish("blocked", self.current_instances)
        if self._applied_last_hour(now) >= config.max_decisions_per_hour:
            reasons.append("scaling rate limit reached for this hour")
            return finish("blocked", self.current_instances)
        if direction > 0 and config.monthly_budget > 0:
            projected = config.monthly_cost(desired)
            if projected > config.monthly_budget:
                reasons.append(
                    f"cost protection: projected monthly cost {projected:.2f} "
                    f"> budget {config.monthly_budget:.2f}"
                )
                return finish("blocked", self.current_instances)
        if direction < 0 and sample.latency_p95_ms is not None:
            if sample.latency_p95_ms > config.slo_latency_p95_ms:
                reasons.append(
                    "SLO protection: p95 latency above budget, "
                    "scale-in blocked"
                )
                return finish("blocked", self.current_instances)

        action = "scale_out" if direction > 0 else "scale_in"
        return finish(action, desired, applied=True)
