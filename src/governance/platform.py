"""Declared governance baseline + gate (issue #98), fail-closed.

Ready means a versioned, independently approved, fresh policy covering
tools, cognitive categories and evolution is declared. It does not
prove every runtime path calls GovernanceService — that wiring is the
integration step.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .config import GovernanceConfig
from .core import (GovernanceContext, GovernanceService, _parse,
                   _reject_secret_fields, policy_from_payload)
from .store import GovernanceStore

REQUIRED_CAPABILITIES = (
    "deny_by_default", "least_privilege", "explicit_policies",
    "no_implicit_privileges", "policy_evaluation_before_sensitive_ops",
    "high_risk_control", "tool_access_control", "tool_parameter_limits",
    "tool_execution_limits", "tool_frequency_limits",
    "tool_risk_classification", "cognitive_action_policy",
    "learning_governance", "knowledge_modification_governance",
    "memory_modification_governance", "evolution_governance",
    "adaptation_governance", "approval_requirements",
    "forbidden_operations", "conditional_operations", "override_control",
    "bypass_prevention", "execution_id_integration",
    "principal_integration", "correlation_id_integration",
    "authentication_integration", "authorization_integration",
    "agent_runtime_integration", "tool_execution_integration",
    "cognitive_learning_integration", "autonomous_evolution_integration",
    "observability_integration", "audit_trail_integration",
    "decision_recording", "denied_action_recording",
    "high_risk_recording", "violation_recording", "fail_safe",
    "versionable_policies", "testable_policies",
    "security_context_preserved", "dependency_injection",
)
COGNITIVE_CATEGORIES = ("learning", "knowledge", "memory", "cognitive")


class GovernancePlatform:
    def __init__(self, config: GovernanceConfig | None = None,
                 store: GovernanceStore | None = None):
        self.config = config or GovernanceConfig()
        self.store = store if store is not None else GovernanceStore(
            self.config.store_path)
        self.service = GovernanceService(
            store=self.store,
            receipt_ttl_seconds=self.config.receipt_ttl_seconds)
        self._declaration: dict | None = None

    def declare(self, payload: dict) -> dict:
        _reject_secret_fields(payload)
        policy = policy_from_payload(payload["policy"])
        self.service.policy = policy
        self._declaration = {
            "capabilities": list(payload.get("capabilities", [])),
            "declared_by": payload.get("declared_by", ""),
            "approved_by": payload.get("approved_by", ""),
            "declared_at": payload.get("declared_at", ""),
        }
        return self.gate()

    def evaluate(self, payload: dict) -> dict:
        _reject_secret_fields(payload)
        ctx = GovernanceContext(
            principal_id=payload.get("principal_id", ""),
            authenticated=bool(payload.get("authenticated", False)),
            execution_id=payload.get("execution_id", ""),
            correlation_id=payload.get("correlation_id", ""),
            roles=tuple(payload.get("roles", ())),
            environment=payload.get("environment", "development"))
        decision = self.service.evaluate(
            ctx, kind=payload.get("kind", "tool"),
            resource=payload.get("resource", ""),
            action=payload.get("action", ""),
            parameters=tuple(payload.get("parameters", ())))
        result = decision.to_dict()
        result.pop("receipt", None)
        result["receipt_issued"] = bool(decision.receipt)
        return result

    def gate(self, now=None) -> dict:
        now = now or datetime.now(timezone.utc)
        blockers: list[str] = []
        policy = self.service.policy
        if policy is None or self._declaration is None:
            return {"status": "insufficient data", "ready": False,
                    "blockers": ["no governance policy declared"],
                    "disclaimer": _DISCLAIMER}
        decl = self._declaration
        missing = [c for c in REQUIRED_CAPABILITIES
                   if c not in decl["capabilities"]]
        if missing:
            blockers.append(f"missing capabilities: {missing}")
        if not decl["declared_by"] or \
                decl["declared_by"] == decl["approved_by"]:
            blockers.append("independent approval required")
        try:
            age = (now - _parse(decl["declared_at"])).days
            if age > self.config.declaration_max_age_days:
                blockers.append("declaration stale")
            policy_age = (now - _parse(policy.declared_at)).days
            if policy_age > self.config.declaration_max_age_days:
                blockers.append("policy stale")
        except Exception:
            blockers.append("invalid declared_at")
        if not policy.tool_policies:
            blockers.append("no tool policies declared")
        categories = {c.category for c in policy.cognitive_policies}
        absent = [c for c in COGNITIVE_CATEGORIES if c not in categories]
        if absent:
            blockers.append(f"cognitive categories missing: {absent}")
        if policy.evolution_policy is None:
            blockers.append("no evolution policy declared")
        if not policy.rules:
            blockers.append("no governance rules declared")
        ready = not blockers
        return {"status": "ready" if ready else "blocked",
                "ready": ready, "blockers": blockers,
                "disclaimer": _DISCLAIMER}


_DISCLAIMER = ("Ready means a versioned, approved, fresh governance "
               "policy is declared; it does not prove every runtime "
               "path evaluates governance before acting.")
