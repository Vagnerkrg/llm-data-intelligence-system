"""Autoscaling controller (V1.32 #160).

Produces *recommendations* with guardrails — cooldown, hysteresis,
max step, rate limit, budget protection and an operator freeze.
No cloud API is ever called; applying a decision stays with the
operator / deployment pipeline (rolling, blue/green or canary).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .config import AutoscalingConfig, POOLS
from .metrics import AutoscalingSample, utcnow_iso

SCALE_DOWN_PLAN = (
    "stop_new_work", "finish_active_work", "persist_state",
    "remove_traffic", "shutdown",
)

RECOVERY_PLANS = {
    "instance_failure": (
        "mark instance unhealthy", "remove from traffic",
        "recommend replacement within max capacity",
        "validate health before returning traffic"),
    "worker_failure": (
        "release job leases", "requeue unfinished jobs",
        "recommend replacement worker", "watch queue depth"),
    "autoscaler_failure": (
        "freeze scaling decisions", "keep current capacity",
        "alert operator", "resume only after health validation"),
    "network_failure": (
        "freeze scaling decisions", "keep current capacity",
        "do not scale on stale metrics", "alert operator"),
}


@dataclass
class ScalingDecision:
    pool: str
    action: str  # scale_up | scale_down | hold | insufficient_data
    previous_instances: int
    desired_instances: int
    reason: str
    trigger: str
    timestamp: str = field(default_factory=utcnow_iso)
    blocked_by: str | None = None
    plan: tuple = ()

    def to_dict(self) -> dict:
        return {
            "pool": self.pool, "action": self.action,
            "previous_instances": self.previous_instances,
            "desired_instances": self.desired_instances,
            "reason": self.reason, "trigger": self.trigger,
            "timestamp": self.timestamp, "blocked_by": self.blocked_by,
            "plan": list(self.plan),
            "audit": {
                "scaling_reason": self.reason,
                "scaling_trigger": self.trigger,
                "previous_capacity": self.previous_instances,
                "new_capacity": self.desired_instances,
            },
        }


class AutoscalingController:
    def __init__(self, config: AutoscalingConfig):
        self.config = config
        self._last_decision_at: dict[str, float] = {}
        self._decision_times: list[float] = []

    def _desired(self, pool: str, sample: AutoscalingSample,
                 current: int) -> tuple[int, str, str] | None:
        cfg = self.config
        if pool == "worker" and sample.queue_depth is not None:
            target = cfg.queue_depth_per_worker_target
            if target > 0:
                desired = math.ceil(sample.queue_depth / target)
                return desired, "queue_depth", (
                    f"queue depth {sample.queue_depth:g} with target "
                    f"{target:g} per worker")
        signals = []
        if sample.cpu_percent is not None:
            signals.append(("cpu", sample.cpu_percent,
                            cfg.cpu_scale_up_percent,
                            cfg.cpu_scale_down_percent))
        if sample.memory_percent is not None:
            signals.append(("memory", sample.memory_percent,
                            cfg.memory_scale_up_percent,
                            cfg.memory_scale_down_percent))
        if sample.latency_p95_ms is not None and pool == "api":
            ratio = sample.latency_p95_ms / cfg.latency_p95_target_ms
            if ratio > 1:
                return current + 1, "latency_p95", (
                    f"p95 {sample.latency_p95_ms:g}ms above target "
                    f"{cfg.latency_p95_target_ms:g}ms")
        for name, value, up, down in signals:
            if value >= up:
                return current + 1, name, f"{name} {value:g}% >= {up:g}%"
        if signals and all(v <= d for _, v, _, d in signals):
            return current - 1, signals[0][0], "all signals below " \
                "scale-down thresholds"
        return None

    def decide(self, pool: str, sample: AutoscalingSample,
               now: float, freeze: bool = False) -> ScalingDecision:
        cfg = self.config
        limits = cfg.pool_limits(pool)
        current = limits.clamp(limits.current_instances)
        if not sample.has_signal:
            return ScalingDecision(
                pool, "insufficient_data", current, current,
                "no measured signal in sample", "none")
        found = self._desired(pool, sample, current)
        if found is None:
            return ScalingDecision(
                pool, "hold", current, current,
                "signals inside hysteresis band", "none")
        desired, trigger, reason = found
        desired = limits.clamp(desired)
        # Controlled scaling: never move more than max_scale_step.
        if desired > current:
            desired = min(desired, current + cfg.max_scale_step)
        elif desired < current:
            desired = max(desired, current - cfg.max_scale_step)
        if desired == current:
            return ScalingDecision(
                pool, "hold", current, current,
                reason + "; already at limit", trigger,
                blocked_by="instance_limit")
        action = "scale_up" if desired > current else "scale_down"
        if freeze:
            return ScalingDecision(pool, "hold", current, current,
                                   reason, trigger, blocked_by="freeze")
        cooldown = (cfg.cooldown_seconds if action == "scale_up"
                    else cfg.scale_down_cooldown_seconds)
        last = self._last_decision_at.get(pool)
        if last is not None and now - last < cooldown:
            return ScalingDecision(pool, "hold", current, current,
                                   reason, trigger, blocked_by="cooldown")
        recent = [t for t in self._decision_times if now - t < 3600]
        if len(recent) >= cfg.max_decisions_per_hour:
            return ScalingDecision(pool, "hold", current, current,
                                   reason, trigger, blocked_by="rate_limit")
        if action == "scale_up" and cfg.monthly_budget > 0:
            total = sum(cfg.pool_limits(p).current_instances for p in POOLS)
            projected = cfg.monthly_cost(total + (desired - current))
            if projected > cfg.monthly_budget:
                return ScalingDecision(
                    pool, "hold", current, current, reason, trigger,
                    blocked_by="budget")
        self._last_decision_at[pool] = now
        self._decision_times = recent + [now]
        plan = SCALE_DOWN_PLAN if action == "scale_down" else ()
        return ScalingDecision(pool, action, current, desired,
                               reason, trigger, plan=plan)

    @staticmethod
    def recovery_plan(scenario: str) -> dict:
        if scenario not in RECOVERY_PLANS:
            raise ValueError(f"unknown failure scenario: {scenario}")
        return {"scenario": scenario,
                "steps": list(RECOVERY_PLANS[scenario]),
                "action": "recommendation_only"}
