"""Capacity platform facade (V1.32 #150).

One entry point tying config, store, forecast, planner, scaling
controller, alerts and reports together for the API and CLI.
"""

from __future__ import annotations

from src.capacity import reports as reports_module
from src.capacity.alerts import evaluate_alerts
from src.capacity.config import CapacityConfig, validate_capacity_config
from src.capacity.forecast import forecast_metric
from src.capacity.planner import plan_capacity
from src.capacity.scaling import ScalingController
from src.capacity.store import CapacityStore
from src.capacity.telemetry import CapacitySample


class CapacityPlatform:
    def __init__(
        self,
        config: CapacityConfig,
        store: CapacityStore | None = None,
        controller: ScalingController | None = None,
    ):
        self.config = config
        self.store = store or CapacityStore(config.data_dir)
        self.controller = controller or ScalingController(config)

    def record_sample(self, sample: CapacitySample) -> dict:
        problems = sample.validate()
        if problems:
            raise ValueError("; ".join(problems))
        self.store.add_sample(sample)
        return {"recorded": True, "sample": sample.to_dict()}

    def analyze(
        self, sample: CapacitySample | None = None, freeze: bool = False
    ) -> dict:
        """Forecast + plan + scaling decision + alerts for one sample."""
        samples = self.store.samples()
        current = sample or (samples[-1] if samples else None)
        if current is None:
            return {
                "status": "insufficient_data",
                "reason": "no capacity sample recorded yet",
            }
        if sample is not None:
            self.record_sample(sample)
            samples = self.store.samples()
        forecast = forecast_metric(samples, "requests_per_minute")
        demand = current.requests_per_minute
        if demand is None and forecast.status == "ok":
            demand = forecast.forecast_1h
        plan = plan_capacity(
            self.config, demand, current_instances=self.controller.current_instances
        )
        decision = self.controller.decide(current, plan=plan, freeze=freeze)
        self.store.add_decision(decision)
        alerts = evaluate_alerts(self.config, current, plan=plan, forecast=forecast)
        return {
            "status": "ok",
            "sample": current.to_dict(),
            "forecast": forecast.to_dict(),
            "plan": plan.to_dict(),
            "decision": decision.to_dict(),
            "alerts": [a.to_dict() for a in alerts],
        }

    def dashboard(self) -> dict:
        samples = self.store.samples()
        latest = samples[-1] if samples else None
        plan = (
            plan_capacity(
                self.config,
                latest.requests_per_minute,
                current_instances=self.controller.current_instances,
            )
            if latest
            else None
        )
        forecast = forecast_metric(samples, "requests_per_minute")
        alerts = (
            evaluate_alerts(self.config, latest, plan=plan, forecast=forecast)
            if latest
            else []
        )
        return {
            "status": "ok" if latest else "insufficient_data",
            "config": self.config.to_dict(),
            "config_problems": validate_capacity_config(self.config),
            "current_instances": self.controller.current_instances,
            "samples": len(samples),
            "latest_sample": latest.to_dict() if latest else None,
            "forecast": forecast.to_dict(),
            "plan": plan.to_dict() if plan else None,
            "alerts": [a.to_dict() for a in alerts],
            "monthly_cost_current": self.config.monthly_cost(
                self.controller.current_instances
            ),
        }

    def report(self, name: str) -> dict:
        return reports_module.build_report(
            self.config, self.store.samples(), self.store.decisions(), name
        )
