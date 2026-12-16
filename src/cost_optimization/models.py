"""Declared-data models for the optimization cycle (issue #149).

Scope boundary: #162 owns prices/budgets/forecasts, #142 owns resource
quotas. This module owns only the cycle: opportunity -> impact analysis ->
approval -> recorded implementation -> post-change verification. It never
executes a change and never invents a price or a saving.
"""
from __future__ import annotations
from dataclasses import dataclass, field

CATEGORIES = {"right_sizing","autoscaling","idle_resource","unused_resource",
  "storage","database","network","observability","ai_model_selection",
  "token_optimization","caching","batch_processing","lifecycle","other"}
ENVIRONMENTS = {"development","testing","staging","production"}
IMPACTS = {"no_impact","acceptable","unacceptable","unknown"}
GUARDRAILS = ("slo","security","reliability","quality")
STATES = ("identified","analyzed","approved","rejected","implemented",
          "verifying","verified","rolled_back","closed")
TRANSITIONS = {
  "identified": {"analyzed","rejected","closed"},
  "analyzed": {"approved","rejected","closed"},
  "approved": {"implemented","closed"},
  "rejected": {"closed"},
  "implemented": {"verifying","rolled_back"},
  "verifying": {"verified","rolled_back"},
  "verified": {"closed"},
  "rolled_back": {"closed"},
  "closed": set(),
}
SECRET_HINTS = ("secret","password","api_key","token_value","credential","private_key")

def reject_secrets(payload, path="payload"):
    if isinstance(payload, dict):
        for k, v in payload.items():
            if any(h in str(k).lower() for h in SECRET_HINTS):
                raise ValueError(f"secret-like field rejected: {path}.{k}")
            reject_secrets(v, f"{path}.{k}")
    elif isinstance(payload, list):
        for i, v in enumerate(payload):
            reject_secrets(v, f"{path}[{i}]")

def _money(raw, name):
    """Declared money only: amount+currency+period+source+declared_by."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"{name} must be an object")
    for f in ("amount","currency","period","source","declared_by"):
        if raw.get(f) in (None, ""):
            raise ValueError(f"{name}.{f} is required (declared data only)")
    amount = float(raw["amount"])
    if amount < 0:
        raise ValueError(f"{name}.amount must be >= 0")
    return {"amount": amount, "currency": str(raw["currency"]).upper(),
            "period": str(raw["period"]), "source": str(raw["source"]),
            "declared_by": str(raw["declared_by"])}

@dataclass
class Opportunity:
    id: str
    title: str
    owner: str
    declared_by: str
    category: str
    target: str
    environment: str = "development"
    baseline_cost: dict | None = None
    estimated_saving: dict | None = None
    impacts: dict = field(default_factory=dict)
    rollback_plan: str = ""
    evidence_refs: list = field(default_factory=list)
    state: str = "identified"
    approval: dict | None = None
    implementation: dict | None = None
    verification: dict | None = None

    @classmethod
    def from_payload(cls, p):
        reject_secrets(p)
        for f in ("id","title","owner","declared_by","category","target"):
            if not p.get(f):
                raise ValueError(f"{f} is required")
        if p["category"] not in CATEGORIES:
            raise ValueError(f"category must be one of {sorted(CATEGORIES)}")
        env = p.get("environment","development")
        if env not in ENVIRONMENTS:
            raise ValueError(f"environment must be one of {sorted(ENVIRONMENTS)}")
        impacts = dict(p.get("impacts") or {})
        for k, v in impacts.items():
            if k not in GUARDRAILS or v not in IMPACTS:
                raise ValueError(f"impacts.{k} must be one of {sorted(IMPACTS)}")
        baseline = _money(p.get("baseline_cost"), "baseline_cost")
        estimate = _money(p.get("estimated_saving"), "estimated_saving")
        if baseline and estimate and (baseline["currency"] != estimate["currency"]
                                     or baseline["period"] != estimate["period"]):
            raise ValueError("estimated_saving must share currency/period with baseline_cost")
        if estimate and baseline and estimate["amount"] > baseline["amount"]:
            raise ValueError("estimated_saving cannot exceed declared baseline_cost")
        return cls(id=str(p["id"]), title=str(p["title"]), owner=str(p["owner"]),
                   declared_by=str(p["declared_by"]), category=p["category"],
                   target=str(p["target"]), environment=env,
                   baseline_cost=baseline, estimated_saving=estimate,
                   impacts=impacts, rollback_plan=str(p.get("rollback_plan","")),
                   evidence_refs=list(p.get("evidence_refs") or []))

    def analysis_gaps(self):
        gaps = []
        if not self.baseline_cost:
            gaps.append("baseline_cost not declared")
        for g in GUARDRAILS:
            if self.impacts.get(g, "unknown") == "unknown":
                gaps.append(f"{g} impact unknown")
            elif self.impacts.get(g) == "unacceptable":
                gaps.append(f"{g} impact unacceptable")
        if not self.rollback_plan:
            gaps.append("rollback_plan missing")
        return gaps

    def to_dict(self):
        return {k: getattr(self, k) for k in
                ("id","title","owner","declared_by","category","target",
                 "environment","baseline_cost","estimated_saving","impacts",
                 "rollback_plan","evidence_refs","state","approval",
                 "implementation","verification")}
