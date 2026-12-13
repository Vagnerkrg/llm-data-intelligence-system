"""FinOps platform facade (V1.32 #162)."""
from __future__ import annotations

from src.finops import analysis
from src.finops.config import FinOpsConfig
from src.finops.models import CostRecord, ResourceRecord
from src.finops.reports import REVIEW_CADENCE, build_report
from src.finops.store import FinOpsStore


class FinOpsPlatform:
    def __init__(self, config: FinOpsConfig | None = None,
                 store: FinOpsStore | None = None):
        self.config = config or FinOpsConfig.from_env()
        self.store = store or FinOpsStore(self.config.data_dir)

    def record_cost(self, data: dict) -> dict:
        record = CostRecord.from_dict(data)
        self.store.add_cost(record)
        self.store.audit("cost_recorded", {
            "environment": record.environment,
            "service": record.service,
            "category": record.category,
            "declared": record.amount is not None,
            "execution_id": record.execution_id or None,
            "deployment_id": record.deployment_id or None,
        })
        return record.to_dict()

    def record_resource(self, data: dict) -> dict:
        record = ResourceRecord.from_dict(data)
        self.store.add_resource(record)
        self.store.audit("resource_recorded", {
            "resource_id": record.resource_id,
            "resource_type": record.resource_type,
            "environment": record.environment,
            "protected": record.protected,
        })
        return record.to_dict()

    def dashboard(self) -> dict:
        records, resources = self.store.costs(), self.store.resources()
        total = analysis.total_cost(records)
        return {
            "environment": self.config.environment,
            "currency": self.config.currency or None,
            "status": "ok" if total is not None else analysis.INSUFFICIENT,
            "total_cost": total,
            "records": len(records),
            "declared_records": len(
                [r for r in records if r.amount is not None]),
            "by_environment": analysis.allocation(records, "environment"),
            "by_service": analysis.allocation(records, "service"),
            "by_category": analysis.allocation(records, "category"),
            "unit_economics": analysis.unit_economics(records),
            "anomalies": analysis.anomalies(
                records, self.config.anomaly_threshold_fraction),
            "idle_resources": analysis.idle_resources(resources, self.config),
            "governance": {
                "budget_owner": self.config.budget_owner or None,
                "resource_owner": self.config.resource_owner or None,
                "approval_threshold": self.config.approval_threshold,
                "review_cadence": REVIEW_CADENCE,
            },
            "audit_events": len(self.store.audit_events()),
        }

    def report(self, name: str, month: str | None = None) -> dict:
        return build_report(name, self.store.costs(),
                            self.store.resources(), self.config, month)

    def cleanup_plan(self, mode: str = "manual") -> dict:
        plan = analysis.cleanup_plan(
            self.store.resources(), self.config, mode)
        self.store.audit("cleanup_planned", {
            "mode": mode, "actions": len(plan["actions"]),
            "protected": len(plan["protected"])})
        return plan

    def approval(self, estimate) -> dict:
        decision = analysis.approval_decision(estimate, self.config)
        self.store.audit("cost_approval_evaluated", {
            "estimate": estimate, "status": decision["status"]})
        return decision

    def protections(self, **kwargs) -> dict:
        return analysis.protection_checks(self.config, **kwargs)

    def optimize(self, slo_at_risk: bool = False) -> dict:
        recs = analysis.optimization_recommendations(
            self.store.costs(), self.store.resources(), self.config,
            slo_at_risk=slo_at_risk)
        self.store.audit("optimization_reviewed",
                         {"recommendations": len(recs),
                          "slo_at_risk": slo_at_risk})
        return {"recommendations": recs, "executed": False}
