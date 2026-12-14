"""Facade for CI/CD gate inventory/validation (issue #123)."""
from __future__ import annotations

from .config import REQUIRED_GATES, STAGES, CicdConfig
from .inventory import analyze_workflow_text
from .store import CicdStore
from .validation import validate_pipeline


class CicdGatesPlatform:
    def __init__(self, config: CicdConfig | None = None):
        self.config = config or CicdConfig.from_env()
        self.store = CicdStore(self.config.store_path)

    def dashboard(self) -> dict:
        events = self.store.replay()
        last = events[-1] if events else None
        return {"stages": list(STAGES),
                "required_gates": dict(REQUIRED_GATES),
                "validations_recorded": len(events),
                "last_verdict": last.get("verdict") if last else None,
                "cost": 0.0}

    def inventory(self, workflow_text: str) -> dict:
        if not (workflow_text or "").strip():
            return {"verdict": "insufficient data", "inventory": None,
                    "cost": 0.0}
        return {"inventory": analyze_workflow_text(workflow_text),
                "cost": 0.0}

    def validate(self, payload: dict) -> dict:
        result = validate_pipeline(payload or {}, self.config)
        self.store.append({
            "kind": "cicd_validation",
            "verdict": result["verdict"],
            "errors": sum(1 for f in result["findings"]
                          if f["level"] == "error"),
            "warnings": sum(1 for f in result["findings"]
                            if f["level"] == "warning"),
        })
        return result
