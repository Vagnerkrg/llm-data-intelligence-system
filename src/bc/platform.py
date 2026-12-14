"""Business continuity facade (V1.32 #161).

Organisational layer only: impact, dependencies, activation, roles,
communication drafts and return-to-operation. Backup/restore/drills
live in src/dr (#152) and are referenced, not duplicated. Drafts
require human approval; nothing here sends messages or activates
anything by itself. Local cost is always 0.0.
"""
from __future__ import annotations

from src.bc.activation import (assign_roles, evaluate_activation,
                               return_to_operation)
from src.bc.bia import analyse_impact
from src.bc.comms import draft_update
from src.bc.config import BusinessContinuityConfig
from src.bc.dependencies import affected_functions, map_dependencies
from src.bc.store import BusinessContinuityStore


class BusinessContinuityPlatform:
    def __init__(self, config: BusinessContinuityConfig | None = None):
        self.config = config or BusinessContinuityConfig.from_env()
        self.store = BusinessContinuityStore(self.config.data_dir)

    def impact(self, functions: list[dict]) -> dict:
        return analyse_impact(functions)

    def dependencies(self, dependencies: list[dict]) -> dict:
        return map_dependencies(dependencies)

    def dependency_failure(self, dependencies: list[dict],
                           failed: str) -> dict:
        return affected_functions(dependencies, failed)

    def activation(self, severity: str, downtime_minutes: float | None,
                   critical_functions_down: list[str]) -> dict:
        result = evaluate_activation(
            severity, downtime_minutes,
            self.config.activation_threshold_minutes,
            critical_functions_down)
        self.store.record("activation_evaluation", result)
        return result

    def roles(self, assignments: dict) -> dict:
        return assign_roles(assignments)

    def draft(self, audience: str, severity: str, summary: str,
              functions: list[str], lead: str = "") -> dict:
        result = draft_update(audience, severity, summary, functions, lead,
                              self.config.update_interval_minutes)
        if result["status"] == "draft":
            self.store.record("communication_draft",
                              {"audience": audience, "severity": severity})
        return result

    def return_checklist(self, completed: list[str]) -> dict:
        result = return_to_operation(completed)
        self.store.record("return_to_operation", result)
        return result

    def dashboard(self) -> dict:
        events = self.store.events()
        return {
            "environment": self.config.environment,
            "critical_functions": list(self.config.functions),
            "activation_threshold_minutes":
                self.config.activation_threshold_minutes,
            "update_interval_minutes": self.config.update_interval_minutes,
            "events_recorded": len(events),
            "activations_recommended": sum(
                1 for e in events
                if e.get("kind") == "activation_evaluation"
                and e.get("activate")),
            "cost": 0.0,
        }

    def metrics(self) -> dict:
        events = self.store.events()
        if not events:
            return {"status": "insufficient data", "events_recorded": 0,
                    "cost": 0.0}
        return {"status": "ok", "events_recorded": len(events),
                "by_kind": {k: sum(1 for e in events if e.get("kind") == k)
                            for k in sorted({e.get("kind") for e in events})},
                "cost": 0.0}
