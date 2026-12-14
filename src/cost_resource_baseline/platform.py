"""Baseline declarado de custo e recursos (issue #129).

Escopo distinto de #142 (quotas/guardrail de provisionamento), #162
(FinOps em moeda) e #149 (ciclo de otimização): inventário classificado
com owner/tagging, políticas por ambiente (alocação, retenção, scaling,
cleanup/shutdown, budget declarado) e monitoramento só de uso declarado.
Nada provisiona, apaga, desliga ou estima preço; sem declaração o
veredito é "insufficient data" (fail-closed).
"""
from __future__ import annotations
from datetime import datetime, timezone
from .config import (COST_CLASSES, CRITICALITIES, ENVIRONMENTS,
                     REQUIRED_TAGS, RESOURCE_KINDS, RETENTION_CLASSES,
                     CostResourceBaselineConfig)
from .models import (parse_datetime, positive_number, reject_secret_fields,
                     require, validate_allocation)
from .store import CostResourceBaselineStore

class CostResourceBaselinePlatform:
    def __init__(self, config=None, store=None, now=None):
        self.config = config or CostResourceBaselineConfig.from_env()
        self.store = store if store is not None else CostResourceBaselineStore(
            self.config.store_path)
        self._now = now or (lambda: datetime.now(timezone.utc))
        self.policies = {}    # environment -> policy
        self.resources = {}   # resource_id -> resource
        self.usage = []       # declared usage samples
        for record in self.store.load():
            self._apply(record["kind"], record["payload"], persist=False)

    # -- declarations ---------------------------------------------------
    def declare_policy(self, payload):
        return self._apply("policy", payload, persist=True)

    def register_resource(self, payload):
        return self._apply("resource", payload, persist=True)

    def record_usage(self, payload):
        return self._apply("usage", payload, persist=True)

    def _apply(self, kind, payload, persist):
        payload = dict(payload or {})
        reject_secret_fields(payload)
        handler = {"policy": self._policy, "resource": self._resource,
                   "usage": self._usage}[kind]
        result = handler(payload)
        if persist:
            self.store.append(kind, payload)
        return result

    def _policy(self, p):
        require(p, "environment", "owner", "declared_by")
        env = p["environment"]
        if env not in ENVIRONMENTS:
            raise ValueError(f"unknown environment: {env}")
        allocations = {}
        for kind, raw in (p.get("allocations") or {}).items():
            if kind not in RESOURCE_KINDS:
                raise ValueError(f"unknown resource kind: {kind}")
            allocations[kind] = validate_allocation(raw, f"allocations.{kind}")
        retention = {}
        for cls, days in (p.get("retention_days") or {}).items():
            if cls not in RETENTION_CLASSES:
                raise ValueError(f"unknown retention class: {cls}")
            retention[cls] = positive_number(days, f"retention_days.{cls}")
        scaling = p.get("scaling") or {}
        min_r = scaling.get("min_replicas")
        max_r = scaling.get("max_replicas")
        if (min_r is None) != (max_r is None):
            raise ValueError("scaling requires min_replicas and max_replicas")
        if min_r is not None:
            if int(min_r) != min_r or int(max_r) != max_r or min_r < 0 or max_r < min_r:
                raise ValueError("invalid scaling replicas")
            if env == "production" and min_r < 1:
                raise ValueError("production scaling min_replicas must be >= 1")
        budget = p.get("budget")
        if budget is not None:
            require(budget, "amount", "currency", "period", "declared_by")
            warn = budget.get("warning_threshold", self.config.warning_utilization)
            crit = budget.get("critical_threshold", self.config.critical_utilization)
            if not 0 < float(warn) < float(crit):
                raise ValueError("budget warning threshold must be below critical")
            budget = {"amount": positive_number(budget["amount"], "budget.amount"),
                      "currency": str(budget["currency"]),
                      "period": str(budget["period"]),
                      "warning_threshold": float(warn),
                      "critical_threshold": float(crit),
                      "declared_by": budget["declared_by"]}
        tags = list(p.get("required_tags") or REQUIRED_TAGS)
        missing_tags = [t for t in REQUIRED_TAGS if t not in tags]
        if missing_tags:
            raise ValueError(f"required_tags missing: {', '.join(missing_tags)}")
        policy = {"environment": env, "owner": p["owner"],
                  "declared_by": p["declared_by"], "allocations": allocations,
                  "retention_days": retention,
                  "scaling": {"min_replicas": min_r, "max_replicas": max_r},
                  "budget": budget, "required_tags": tags,
                  "cleanup_policy": p.get("cleanup_policy"),
                  "shutdown_policy": p.get("shutdown_policy"),
                  "runaway_protection": p.get("runaway_protection")}
        self.policies[env] = policy
        return {"declared": True, "environment": env}

    def _resource(self, p):
        require(p, "resource_id", "environment", "service", "owner", "kind",
                "criticality", "cost_class", "allocation", "tags",
                "declared_by")
        if p["environment"] not in ENVIRONMENTS:
            raise ValueError(f"unknown environment: {p['environment']}")
        if p["kind"] not in RESOURCE_KINDS:
            raise ValueError(f"unknown resource kind: {p['kind']}")
        if p["criticality"] not in CRITICALITIES:
            raise ValueError(f"unknown criticality: {p['criticality']}")
        if p["cost_class"] not in COST_CLASSES:
            raise ValueError(f"unknown cost_class: {p['cost_class']}")
        tags = p["tags"]
        if not isinstance(tags, dict):
            raise ValueError("tags must be an object")
        for tag in REQUIRED_TAGS:
            if not tags.get(tag):
                raise ValueError(f"missing required tag: {tag}")
        if tags["environment"] != p["environment"]:
            raise ValueError("environment tag must match environment")
        if tags["service"] != p["service"]:
            raise ValueError("service tag must match service")
        if tags["owner"] != p["owner"]:
            raise ValueError("owner tag must match owner")
        retention_class = p.get("retention_class")
        if retention_class is not None and retention_class not in RETENTION_CLASSES:
            raise ValueError(f"unknown retention class: {retention_class}")
        replicas = p.get("replicas")
        if replicas is not None and (int(replicas) != replicas or replicas < 0):
            raise ValueError("replicas must be a non-negative integer")
        resource = {"resource_id": p["resource_id"],
                    "environment": p["environment"], "service": p["service"],
                    "owner": p["owner"], "kind": p["kind"],
                    "criticality": p["criticality"],
                    "cost_class": p["cost_class"],
                    "allocation": validate_allocation(p["allocation"]),
                    "tags": dict(tags), "retention_class": retention_class,
                    "replicas": replicas, "declared_by": p["declared_by"]}
        self.resources[p["resource_id"]] = resource
        return {"registered": True, "resource_id": p["resource_id"]}

    def _usage(self, p):
        require(p, "resource_id", "observed_at", "used", "unit",
                "declared_by")
        resource = self.resources.get(p["resource_id"])
        if resource is None:
            raise ValueError(f"unknown resource: {p['resource_id']}")
        if p["unit"] != resource["allocation"]["unit"]:
            raise ValueError("usage unit must match allocation unit")
        cost = p.get("declared_cost")
        if cost is not None:
            require(cost, "amount", "currency", "period", "source",
                    "declared_by")
            cost = {"amount": positive_number(cost["amount"], "cost.amount",
                                              allow_zero=True),
                    "currency": str(cost["currency"]),
                    "period": str(cost["period"]), "source": cost["source"],
                    "declared_by": cost["declared_by"]}
        sample = {"resource_id": p["resource_id"],
                  "observed_at": parse_datetime(p["observed_at"],
                                                "observed_at").isoformat(),
                  "used": positive_number(p["used"], "used", allow_zero=True),
                  "unit": p["unit"], "declared_cost": cost,
                  "declared_by": p["declared_by"]}
        self.usage.append(sample)
        return {"recorded": True, "resource_id": p["resource_id"]}

    # -- evaluation -----------------------------------------------------
    def evaluate(self, now=None):
        now = now or self._now()
        blockers, warnings = [], []
        if not self.policies or not self.resources:
            return {"status": "insufficient data", "baseline_ready": False,
                    "blockers": ["no declared policy/resource baseline"],
                    "warnings": [], "resources": [], "environments": {}}
        envs = {}
        for env in sorted({r["environment"] for r in self.resources.values()}):
            policy = self.policies.get(env)
            envs[env] = {"policy_declared": policy is not None,
                         "resources": 0, "budget": None}
            if policy is None:
                blockers.append(f"{env}: resources without declared policy")
                continue
            if env == "development" and not policy["shutdown_policy"]:
                warnings.append("development: no shutdown policy declared")
            if not policy["cleanup_policy"]:
                warnings.append(f"{env}: no cleanup policy declared")
            if not policy["runaway_protection"]:
                warnings.append(f"{env}: no runaway protection declared")
            for cls in RETENTION_CLASSES:
                if cls not in policy["retention_days"]:
                    blockers.append(f"{env}: retention not declared for {cls}")
        rows = []
        for resource in sorted(self.resources.values(),
                               key=lambda r: r["resource_id"]):
            env = resource["environment"]
            envs[env]["resources"] += 1
            policy = self.policies.get(env)
            findings = []
            if policy:
                alloc = policy["allocations"].get(resource["kind"])
                if alloc is None:
                    findings.append("no environment allocation for kind")
                elif alloc["unit"] != resource["allocation"]["unit"]:
                    findings.append("allocation unit differs from environment")
                elif resource["allocation"]["limit"] > alloc["limit"]:
                    findings.append("resource limit exceeds environment allocation")
                if resource["retention_class"] and \
                        resource["retention_class"] not in policy["retention_days"]:
                    findings.append("retention class without declared retention")
                max_r = policy["scaling"]["max_replicas"]
                if max_r is not None and resource["replicas"] is not None \
                        and resource["replicas"] > max_r:
                    findings.append("replicas exceed scaling guardrail")
            if env == "production" and resource["criticality"] == "ephemeral":
                findings.append("ephemeral resource in production")
            if env == "development" and resource["criticality"] == "critical":
                warnings.append(f"{resource['resource_id']}: critical resource "
                                "in development")
            samples = sorted((s for s in self.usage
                              if s["resource_id"] == resource["resource_id"]),
                             key=lambda s: s["observed_at"])
            utilization = None
            if not samples:
                findings.append("no declared usage sample")
            else:
                latest = samples[-1]
                age_h = (now - parse_datetime(latest["observed_at"],
                                              "observed_at")).total_seconds() / 3600
                if age_h > self.config.usage_stale_hours:
                    findings.append("usage sample stale")
                utilization = latest["used"] / resource["allocation"]["limit"]
                if utilization >= 1.0:
                    findings.append("resource exhaustion: usage at/above limit")
                elif utilization >= self.config.critical_utilization:
                    findings.append("critical utilization threshold reached")
                elif utilization >= self.config.warning_utilization:
                    warnings.append(f"{resource['resource_id']}: warning "
                                    "utilization threshold reached")
                if len(samples) >= 2 and samples[-2]["used"] > 0:
                    ratio = latest["used"] / samples[-2]["used"]
                    if ratio >= self.config.anomaly_factor:
                        warnings.append(f"{resource['resource_id']}: usage "
                                        f"anomaly x{ratio:.2f} vs previous "
                                        "declared sample")
            blockers += [f"{resource['resource_id']}: {f}" for f in findings]
            rows.append({**resource, "utilization": utilization,
                         "findings": findings})
        for env, info in envs.items():
            policy = self.policies.get(env)
            if not policy or not policy["budget"]:
                continue
            budget = policy["budget"]
            declared = [s["declared_cost"] for s in self.usage
                        if s["declared_cost"]
                        and self.resources[s["resource_id"]]["environment"] == env
                        and s["declared_cost"]["currency"] == budget["currency"]
                        and s["declared_cost"]["period"] == budget["period"]]
            if not declared:
                info["budget"] = {"status": "insufficient data",
                                  "declared_cost_samples": 0}
                warnings.append(f"{env}: budget declared but no declared "
                                "cost samples")
                continue
            total = sum(c["amount"] for c in declared)
            ratio = total / budget["amount"]
            status = ("critical" if ratio >= budget["critical_threshold"]
                      else "warning" if ratio >= budget["warning_threshold"]
                      else "normal")
            info["budget"] = {"status": status,
                              "declared_cost_total": total,
                              "currency": budget["currency"],
                              "period": budget["period"],
                              "budget_ratio": ratio,
                              "declared_cost_samples": len(declared),
                              "partial": True}
            if status == "critical":
                blockers.append(f"{env}: declared cost at critical budget "
                                "threshold")
            elif status == "warning":
                warnings.append(f"{env}: declared cost at warning budget "
                                "threshold")
        ready = not blockers
        return {"status": "ready" if ready else "blocked",
                "baseline_ready": ready, "blockers": blockers,
                "warnings": warnings, "resources": rows,
                "environments": envs, "cost_usd": 0.0,
                "note": "declared data only; no price or usage invented"}

    def cleanup_plan(self):
        """Plano apenas: nunca apaga/desliga; produção sempre protegida."""
        ev = self.evaluate()
        plan = []
        for row in ev["resources"]:
            if row["environment"] == "production":
                continue
            if row["criticality"] == "ephemeral" or \
                    "usage sample stale" in row["findings"]:
                plan.append({"resource_id": row["resource_id"],
                             "environment": row["environment"],
                             "action": "review_for_cleanup",
                             "requires_owner_approval": True,
                             "executed": False})
        return {"plan": plan, "executed": False}

    def dashboard(self):
        ev = self.evaluate()
        return {"status": ev["status"], "baseline_ready": ev["baseline_ready"],
                "policies": len(self.policies),
                "resources": len(self.resources),
                "usage_samples": len(self.usage),
                "blockers": ev["blockers"], "warnings": ev["warnings"],
                "environments": ev["environments"], "cost_usd": 0.0}
