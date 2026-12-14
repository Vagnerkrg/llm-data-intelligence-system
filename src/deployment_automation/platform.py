"""Facade: planejar (idempotente), aprovar, executar em dry-run, cancelar."""
from __future__ import annotations
from datetime import datetime, timezone
from .config import AutomationConfig
from .core import (ConcurrencyGuard, DeploymentPlan, DeploymentRequest,
                   TERMINAL, build_plan)
from .store import DeploymentStore

def _now() -> str: return datetime.now(timezone.utc).isoformat()

class DeploymentAutomation:
    def __init__(self, cfg: AutomationConfig | None = None,
                 store: DeploymentStore | None = None):
        self.cfg = cfg or AutomationConfig.from_env()
        self.store = store or DeploymentStore(self.cfg.store_path)
        self.guard = ConcurrencyGuard()

    def plan(self, req: DeploymentRequest) -> dict:
        if not self.cfg.enabled:
            return {"status": "disabled", "errors": ["automation disabled"]}
        errors = req.validate(self.cfg)
        if errors:
            return {"status": "rejected", "errors": errors}
        plan = build_plan(req, self.cfg)
        existing = self.store.by_key(plan.key)
        if existing and existing.get("state") in TERMINAL + ("running",):
            # Idempotência: mesmo plano não roda duas vezes.
            return {"status": "already_recorded", "plan": existing}
        if not self.guard.acquire(req.environment, plan.key):
            return {"status": "conflict",
                    "errors": [f"environment {req.environment} locked by another deployment"]}
        record = plan.to_dict()
        record.update({"requested_by": req.requested_by, "created_at": _now(),
                       "cost_usd": 0.0})
        record["audit"].append({"event": "planned", "at": _now(),
                                "dry_run": plan.dry_run})
        self.store.append(record)
        return {"status": "planned", "plan": record}

    def execute_dry_run(self, key: str, post_evidence: dict | None = None) -> dict:
        """Execução simulada: valida evidências declaradas, não aplica nada."""
        record = self.store.by_key(key)
        if not record:
            return {"status": "not_found", "errors": [f"unknown deployment key {key}"]}
        if record.get("state") in TERMINAL:
            return {"status": "already_recorded", "plan": record}
        evidence = post_evidence or {}
        missing = [s["step"] for s in record["steps"]
                   if s["step"] in ("health_validation", "smoke_tests")
                   and evidence.get(s["step"]) is not True]
        record = dict(record)
        record["attempts"] = int(record.get("attempts", 0)) + 1
        if missing:
            # Sem evidência fresca nunca declara sucesso; retry limitado.
            if record["attempts"] > self.cfg.max_retries:
                record["state"] = "failed"
                record["audit"].append({"event": "failed_missing_evidence",
                                        "missing": missing, "at": _now()})
            else:
                record["state"] = "verifying"
                record["audit"].append({"event": "awaiting_evidence",
                                        "missing": missing, "at": _now()})
        else:
            record["state"] = "succeeded"
            record["audit"].append({"event": "dry_run_succeeded", "at": _now()})
        self.store.append(record)
        if record["state"] in TERMINAL:
            self.guard.release(record["environment"], key)
        return {"status": record["state"], "plan": record}

    def cancel(self, key: str, by: str) -> dict:
        record = self.store.by_key(key)
        if not record:
            return {"status": "not_found", "errors": [f"unknown deployment key {key}"]}
        if record.get("state") in TERMINAL:
            return {"status": "already_recorded", "plan": record}
        record = dict(record); record["state"] = "cancelled"
        record["audit"].append({"event": "cancelled", "by": by, "at": _now()})
        self.store.append(record)
        self.guard.release(record["environment"], key)
        return {"status": "cancelled", "plan": record}

    def status(self) -> dict:
        records = self.store.all()
        latest: dict[str, dict] = {}
        for rec in records: latest[rec.get("key", "")] = rec
        if not latest:
            return {"status": "insufficient data", "deployments": 0, "cost_usd": 0.0}
        by_state: dict[str, int] = {}
        for rec in latest.values():
            by_state[rec.get("state", "?")] = by_state.get(rec.get("state", "?"), 0) + 1
        return {"status": "ok", "deployments": len(latest),
                "by_state": by_state, "cost_usd": 0.0}
