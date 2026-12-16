"""Tool & cognitive governance core (issue #98). Stdlib only.

Deny-by-default policy evaluation for tools, cognitive actions and
autonomous evolution. No implicit privileges: unknown tool/action,
unauthenticated principal, undeclared parameter or missing policy all
deny. Decisions are allow / deny / require_approval, recorded with
execution_id, principal and correlation_id. Parameter *values* never
enter governance — only parameter names are evaluated, and secret-like
field names are rejected outright.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum

_SECRET_HINTS = ("secret", "password", "token", "api_key", "credential",
                 "private_key", "authorization")


def _reject_secret_fields(payload, path=""):
    if isinstance(payload, dict):
        for key, value in payload.items():
            name = str(key).lower()
            if any(hint in name for hint in _SECRET_HINTS):
                raise ValueError(f"secret-like field rejected: {path}{key}")
            _reject_secret_fields(value, f"{path}{key}.")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            _reject_secret_fields(item, path)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(value):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return list(RiskLevel).index(self)


class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


@dataclass(frozen=True)
class GovernanceContext:
    principal_id: str = ""
    authenticated: bool = False
    execution_id: str = ""
    correlation_id: str = ""
    roles: tuple = ()
    environment: str = "development"


@dataclass(frozen=True)
class ResourcePermission:
    resource: str
    actions: tuple = ()


@dataclass(frozen=True)
class ActionPermission:
    action: str
    resources: tuple = ()


@dataclass(frozen=True)
class GovernanceRule:
    rule_id: str
    effect: str  # allow | deny | require_approval
    resource: str
    actions: tuple = ()
    roles: tuple = ()
    principals: tuple = ()

    def __post_init__(self):
        if self.effect not in ("allow", "deny", "require_approval"):
            raise ValueError("invalid rule effect")
        if self.effect == "allow" and self.resource.strip() in ("*", ""):
            raise ValueError("wildcard allow violates least privilege")
        if not self.rule_id or not self.resource:
            raise ValueError("rule_id and resource required")

    def matches(self, ctx: GovernanceContext, resource: str,
                action: str) -> bool:
        if self.resource.endswith("*"):
            if not resource.startswith(self.resource[:-1]):
                return False
        elif resource != self.resource:
            return False
        if self.actions and action not in self.actions:
            return False
        if self.principals and ctx.principal_id not in self.principals:
            return False
        if self.roles and not set(self.roles) & set(ctx.roles):
            return False
        return True


@dataclass(frozen=True)
class ToolPolicy:
    tool: str
    risk_level: str = "medium"
    allowed_parameters: tuple = ()
    forbidden_parameters: tuple = ()
    max_executions_per_execution: int = 0  # 0 = not declared
    max_per_window: int = 0
    window_minutes: int = 60
    enabled: bool = True

    def __post_init__(self):
        RiskLevel(self.risk_level)
        if not self.tool:
            raise ValueError("tool required")


@dataclass(frozen=True)
class CognitivePolicy:
    category: str  # learning | knowledge | memory | cognitive
    risk_level: str = "medium"
    allowed_actions: tuple = ()
    forbidden_actions: tuple = ()
    require_approval_actions: tuple = ()

    def __post_init__(self):
        RiskLevel(self.risk_level)
        if self.category not in ("learning", "knowledge", "memory",
                                 "cognitive"):
            raise ValueError("invalid cognitive category")


@dataclass(frozen=True)
class EvolutionPolicy:
    risk_level: str = "high"
    allowed_actions: tuple = ()
    forbidden_actions: tuple = ()
    require_approval_actions: tuple = ()
    autonomous_allowed: bool = False

    def __post_init__(self):
        RiskLevel(self.risk_level)


@dataclass(frozen=True)
class GovernancePolicy:
    policy_id: str
    version: str
    declared_by: str
    approved_by: str
    declared_at: str
    rules: tuple = ()
    tool_policies: tuple = ()
    cognitive_policies: tuple = ()
    evolution_policy: EvolutionPolicy | None = None
    forbidden_operations: tuple = ()  # "resource:action"
    approval_risk_threshold: str = "high"

    def __post_init__(self):
        if not self.policy_id or not self.version:
            raise ValueError("policy_id and version required (versionable)")
        if not self.declared_by or not self.approved_by:
            raise ValueError("declared_by and approved_by required")
        if self.declared_by == self.approved_by:
            raise ValueError("approver must differ from declarant")
        RiskLevel(self.approval_risk_threshold)
        _parse(self.declared_at)


@dataclass
class GovernanceDecision:
    decision: str
    policy_id: str
    principal_id: str
    resource: str
    action: str
    risk_level: str
    execution_id: str
    correlation_id: str
    reason: str
    kind: str = "tool"
    timestamp: str = ""
    receipt: str = ""
    violation: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "GovernanceDecision":
        return cls(**{k: data.get(k, "") for k in cls.__dataclass_fields__})


class GovernanceService:
    """Policy evaluation before sensitive operations. Fail safely."""

    def __init__(self, policy: GovernancePolicy | None = None,
                 store=None, receipt_ttl_seconds: int = 300):
        self.policy = policy
        self.store = store
        self.receipt_ttl_seconds = receipt_ttl_seconds
        self._decisions: list[GovernanceDecision] = (
            store.load() if store else [])
        self._receipts: dict[str, dict] = {}
        self.failures = 0

    # -- evaluation -------------------------------------------------
    def evaluate(self, ctx: GovernanceContext, *, kind: str,
                 resource: str, action: str,
                 parameters: tuple = (), now=None) -> GovernanceDecision:
        try:
            return self._evaluate(ctx, kind=kind, resource=resource,
                                  action=action, parameters=parameters,
                                  now=now or _now())
        except Exception:  # governance failures fail safely (deny)
            self.failures += 1
            return self._record(ctx, kind, resource, action,
                                Decision.DENY, RiskLevel.CRITICAL,
                                "governance failure: fail safely",
                                now or _now(), violation=True)

    def _evaluate(self, ctx, *, kind, resource, action, parameters, now):
        for name in parameters:
            if any(h in str(name).lower() for h in _SECRET_HINTS):
                return self._record(ctx, kind, resource, action,
                                    Decision.DENY, RiskLevel.HIGH,
                                    "secret-like parameter rejected", now,
                                    violation=True)
        if not ctx.authenticated or not ctx.principal_id:
            return self._record(ctx, kind, resource, action, Decision.DENY,
                                RiskLevel.HIGH, "unauthenticated principal",
                                now, violation=True)
        if self.policy is None:
            return self._record(ctx, kind, resource, action, Decision.DENY,
                                RiskLevel.HIGH,
                                "no governance policy declared", now,
                                violation=True)
        policy = self.policy
        if f"{resource}:{action}" in policy.forbidden_operations:
            return self._record(ctx, kind, resource, action, Decision.DENY,
                                RiskLevel.CRITICAL, "forbidden operation",
                                now, violation=True)
        risk, gate = self._classify(kind, resource, action, parameters,
                                    ctx, now)
        if gate is not None:
            return self._record(ctx, kind, resource, action, gate[0],
                                risk, gate[1], now,
                                violation=gate[0] is Decision.DENY)
        matched = [r for r in policy.rules
                   if r.matches(ctx, resource, action)]
        if any(r.effect == "deny" for r in matched):
            return self._record(ctx, kind, resource, action, Decision.DENY,
                                risk, "explicit deny rule", now,
                                violation=True)
        if any(r.effect == "require_approval" for r in matched):
            return self._record(ctx, kind, resource, action,
                                Decision.REQUIRE_APPROVAL, risk,
                                "conditional operation: approval required",
                                now)
        if risk.rank >= RiskLevel(policy.approval_risk_threshold).rank:
            return self._record(ctx, kind, resource, action,
                                Decision.REQUIRE_APPROVAL, risk,
                                "high-risk operation requires approval", now)
        if not any(r.effect == "allow" for r in matched):
            return self._record(ctx, kind, resource, action, Decision.DENY,
                                risk, "deny by default: no allow rule", now,
                                violation=True)
        return self._record(ctx, kind, resource, action, Decision.ALLOW,
                            risk, "explicitly allowed by policy", now)

    def _classify(self, kind, resource, action, parameters, ctx, now):
        """Return (risk, gate|None); gate short-circuits evaluation."""
        policy = self.policy
        if kind == "tool":
            tool = next((t for t in policy.tool_policies
                         if t.tool == resource), None)
            if tool is None:
                return RiskLevel.HIGH, (Decision.DENY,
                                        "unknown tool: no implicit privilege")
            risk = RiskLevel(tool.risk_level)
            if not tool.enabled:
                return risk, (Decision.DENY, "tool disabled by policy")
            bad = [p for p in parameters
                   if p in tool.forbidden_parameters
                   or (tool.allowed_parameters
                       and p not in tool.allowed_parameters)]
            if bad:
                return risk, (Decision.DENY,
                              f"parameter not permitted: {sorted(bad)}")
            limit = self._check_limits(tool, ctx, resource, now)
            if limit:
                return risk, (Decision.DENY, limit)
            return risk, None
        if kind in ("learning", "knowledge", "memory", "cognitive"):
            cat = next((c for c in policy.cognitive_policies
                        if c.category == kind), None)
            if cat is None:
                return RiskLevel.HIGH, (Decision.DENY,
                                        "no cognitive policy declared")
            risk = RiskLevel(cat.risk_level)
            if action in cat.forbidden_actions:
                return risk, (Decision.DENY, "forbidden cognitive action")
            if cat.allowed_actions and action not in cat.allowed_actions \
                    and action not in cat.require_approval_actions:
                return risk, (Decision.DENY,
                              "cognitive action not explicitly allowed")
            if action in cat.require_approval_actions:
                return risk, (Decision.REQUIRE_APPROVAL,
                              "sensitive cognitive operation")
            return risk, None
        if kind == "evolution":
            evo = policy.evolution_policy
            if evo is None:
                return RiskLevel.CRITICAL, (Decision.DENY,
                                            "no evolution policy declared")
            risk = RiskLevel(evo.risk_level)
            if action in evo.forbidden_actions:
                return risk, (Decision.DENY, "forbidden evolution action")
            if not evo.autonomous_allowed:
                return risk, (Decision.REQUIRE_APPROVAL,
                              "autonomous evolution requires approval")
            if evo.allowed_actions and action not in evo.allowed_actions:
                return risk, (Decision.DENY,
                              "evolution action not explicitly allowed")
            if action in evo.require_approval_actions:
                return risk, (Decision.REQUIRE_APPROVAL,
                              "adaptation requires approval")
            return risk, None
        return RiskLevel.HIGH, (Decision.DENY, f"unknown kind: {kind}")

    def _check_limits(self, tool, ctx, resource, now):
        prior = [d for d in self._decisions
                 if d.resource == resource and d.kind == "tool"
                 and d.decision == Decision.ALLOW.value]
        if tool.max_executions_per_execution and ctx.execution_id:
            count = sum(1 for d in prior
                        if d.execution_id == ctx.execution_id)
            if count >= tool.max_executions_per_execution:
                return "tool execution limit reached for execution"
        if tool.max_per_window:
            start = now - timedelta(minutes=tool.window_minutes)
            count = sum(1 for d in prior
                        if d.principal_id == ctx.principal_id
                        and _parse(d.timestamp) >= start)
            if count >= tool.max_per_window:
                return "tool frequency limit reached"
        return None

    def _record(self, ctx, kind, resource, action, decision, risk, reason,
                now, violation=False) -> GovernanceDecision:
        record = GovernanceDecision(
            decision=decision.value,
            policy_id=self.policy.policy_id if self.policy else "",
            principal_id=ctx.principal_id, resource=resource, action=action,
            risk_level=risk.value, execution_id=ctx.execution_id,
            correlation_id=ctx.correlation_id, reason=reason, kind=kind,
            timestamp=now.isoformat(), violation=violation)
        if decision is Decision.ALLOW:
            record.receipt = secrets.token_hex(16)
            self._receipts[record.receipt] = {
                "resource": resource, "action": action,
                "principal_id": ctx.principal_id,
                "execution_id": ctx.execution_id,
                "expires_at": now + timedelta(
                    seconds=self.receipt_ttl_seconds), "used": False}
        self._decisions.append(record)
        if self.store:
            self.store.append(record)
        return record

    # -- bypass prevention -------------------------------------------
    def consume_receipt(self, receipt: str, *, resource: str, action: str,
                        principal_id: str, execution_id: str = "",
                        now=None) -> bool:
        """Tool execution must present a fresh, matching, single-use
        receipt from an ALLOW decision; anything else is a bypass."""
        entry = self._receipts.get(receipt or "")
        if not entry or entry["used"]:
            return False
        if (now or _now()) > entry["expires_at"]:
            return False
        if (entry["resource"], entry["action"], entry["principal_id"]) != \
                (resource, action, principal_id):
            return False
        if entry["execution_id"] and execution_id != entry["execution_id"]:
            return False
        entry["used"] = True
        return True

    # -- override control ---------------------------------------------
    def override(self, ctx: GovernanceContext, decision: GovernanceDecision,
                 *, approver: str, reason: str, now=None):
        """Override only require_approval, by a second person, with a
        reason. Deny/forbidden/critical can never be overridden."""
        now = now or _now()
        if decision.decision != Decision.REQUIRE_APPROVAL.value:
            raise ValueError("only require_approval can be overridden")
        if not approver or approver == ctx.principal_id:
            raise ValueError("override approver must differ from principal")
        if not reason.strip():
            raise ValueError("override reason required")
        return self._record(ctx, decision.kind, decision.resource,
                            decision.action, Decision.ALLOW,
                            RiskLevel(decision.risk_level),
                            f"approved by {approver}: {reason}", now)

    # -- reporting ------------------------------------------------------
    def decisions(self) -> list[GovernanceDecision]:
        return list(self._decisions)

    def summary(self) -> dict:
        counts = {d.value: 0 for d in Decision}
        for record in self._decisions:
            counts[record.decision] = counts.get(record.decision, 0) + 1
        return {
            "policy_id": self.policy.policy_id if self.policy else None,
            "decisions": counts,
            "denied": counts[Decision.DENY.value],
            "high_risk": sum(1 for d in self._decisions
                             if d.risk_level in ("high", "critical")),
            "violations": sum(1 for d in self._decisions if d.violation),
            "failures": self.failures,
            "cost": 0.0,
        }


def policy_from_payload(payload: dict) -> GovernancePolicy:
    _reject_secret_fields(payload)
    evo = payload.get("evolution_policy")
    return GovernancePolicy(
        policy_id=payload["policy_id"], version=str(payload["version"]),
        declared_by=payload["declared_by"],
        approved_by=payload["approved_by"],
        declared_at=payload["declared_at"],
        rules=tuple(GovernanceRule(
            rule_id=r["rule_id"], effect=r["effect"], resource=r["resource"],
            actions=tuple(r.get("actions", ())),
            roles=tuple(r.get("roles", ())),
            principals=tuple(r.get("principals", ())))
            for r in payload.get("rules", [])),
        tool_policies=tuple(ToolPolicy(
            tool=t["tool"], risk_level=t.get("risk_level", "medium"),
            allowed_parameters=tuple(t.get("allowed_parameters", ())),
            forbidden_parameters=tuple(t.get("forbidden_parameters", ())),
            max_executions_per_execution=int(
                t.get("max_executions_per_execution", 0)),
            max_per_window=int(t.get("max_per_window", 0)),
            window_minutes=int(t.get("window_minutes", 60)),
            enabled=bool(t.get("enabled", True)))
            for t in payload.get("tool_policies", [])),
        cognitive_policies=tuple(CognitivePolicy(
            category=c["category"], risk_level=c.get("risk_level", "medium"),
            allowed_actions=tuple(c.get("allowed_actions", ())),
            forbidden_actions=tuple(c.get("forbidden_actions", ())),
            require_approval_actions=tuple(
                c.get("require_approval_actions", ())))
            for c in payload.get("cognitive_policies", [])),
        evolution_policy=EvolutionPolicy(
            risk_level=evo.get("risk_level", "high"),
            allowed_actions=tuple(evo.get("allowed_actions", ())),
            forbidden_actions=tuple(evo.get("forbidden_actions", ())),
            require_approval_actions=tuple(
                evo.get("require_approval_actions", ())),
            autonomous_allowed=bool(evo.get("autonomous_allowed", False)))
        if evo else None,
        forbidden_operations=tuple(payload.get("forbidden_operations", ())),
        approval_risk_threshold=payload.get("approval_risk_threshold",
                                            "high"))


def decision_fingerprint(decision: GovernanceDecision) -> str:
    payload = json.dumps(decision.to_dict(), sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()
