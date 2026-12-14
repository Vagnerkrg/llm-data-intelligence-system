"""Declared Infrastructure-as-Code governance (issue #131).

Governs the IaC *baseline* only: modules, environments, variables/outputs,
plan/diff review, destroy control, state management, drift observations and
reproducibility evidence. Nothing here provisions, applies, destroys or
contacts a cloud provider; the existing provider-neutral IaC (#153) and the
deployment automation (#126) remain the execution path. Undeclared facts are
"insufficient data" (fail-closed), never assumed.
"""
from __future__ import annotations
from datetime import datetime, timezone
from .config import IacGovernanceConfig
from .models import (ENVIRONMENTS, MODULE_CATEGORIES, NAME_RE, PLAN_ACTIONS,
                     REQUIRED_TAGS, STRICT_ENVIRONMENTS, VALIDATION_KINDS,
                     reject_secret_fields)
from .store import JsonlStore

DISCLAIMER = ("Declared IaC governance only: no infrastructure is provisioned, "
              "applied or destroyed here, and 'ready' does not prove the real "
              "infrastructure matches the declaration.")

def _now():
    return datetime.now(timezone.utc)

def _parse_ts(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

def _age_days(value, now):
    parsed = _parse_ts(value)
    return None if parsed is None else (now - parsed).total_seconds() / 86400.0

class IacGovernancePlatform:
    def __init__(self, config=None, now=None):
        self.config = config or IacGovernanceConfig()
        self._now = now or _now
        self.store = JsonlStore(self.config.store_path)
        self.modules = {}
        self.environments = {}
        self.plans = {}
        self.drift = []
        self.reproducibility = {}
        for record in self.store.records:
            self._apply(record["kind"], record["payload"], persist=False)

    # -- declarations -----------------------------------------------------
    def declare_module(self, payload):
        return self._declare("module", payload)

    def declare_environment(self, payload):
        return self._declare("environment", payload)

    def declare_plan(self, payload):
        return self._declare("plan", payload)

    def approve_plan(self, payload):
        return self._declare("plan_approval", payload)

    def declare_drift(self, payload):
        return self._declare("drift", payload)

    def declare_reproducibility(self, payload):
        return self._declare("reproducibility", payload)

    def _declare(self, kind, payload):
        reject_secret_fields(payload or {})
        result = self._apply(kind, payload or {}, persist=True)
        return {"accepted": True, "kind": kind, "result": result,
                "disclaimer": DISCLAIMER}

    def _apply(self, kind, payload, persist):
        handler = {
            "module": self._apply_module,
            "environment": self._apply_environment,
            "plan": self._apply_plan,
            "plan_approval": self._apply_approval,
            "drift": self._apply_drift,
            "reproducibility": self._apply_reproducibility,
        }[kind]
        result = handler(payload)
        if persist:
            self.store.append(kind, payload)
        return result

    def _apply_module(self, payload):
        name = str(payload.get("name", "")).strip()
        category = str(payload.get("category", "")).strip()
        owner = str(payload.get("owner", "")).strip()
        if not NAME_RE.match(name):
            raise ValueError("module name must match naming convention ^[a-z][a-z0-9-]{1,62}$")
        if category not in MODULE_CATEGORIES:
            raise ValueError(f"category must be one of {MODULE_CATEGORIES}")
        if not owner:
            raise ValueError("module owner is required")
        if not str(payload.get("source_ref", "")).strip():
            raise ValueError("module source_ref (versioned code reference) is required")
        if not str(payload.get("version", "")).strip():
            raise ValueError("module version is required (immutable, pinned)")
        tags = payload.get("tags") or {}
        missing = [t for t in REQUIRED_TAGS if not str(tags.get(t, "")).strip()]
        if missing:
            raise ValueError(f"module tags missing: {missing}")
        self.modules[name] = dict(payload, name=name, category=category, owner=owner)
        return {"module": name}

    def _apply_environment(self, payload):
        env = str(payload.get("environment", "")).strip()
        if env not in ENVIRONMENTS:
            raise ValueError(f"environment must be one of {ENVIRONMENTS}")
        modules = payload.get("modules") or []
        if not isinstance(modules, list) or not modules:
            raise ValueError("environment must declare its modules")
        variables = payload.get("variables") or {}
        if not isinstance(variables, dict):
            raise ValueError("variables must be a mapping of non-secret values")
        for key, value in variables.items():
            if isinstance(value, str) and "=" in value and len(value) > 64:
                raise ValueError(f"variable {key} looks like an embedded secret value")
        secret_refs = payload.get("secret_references") or []
        for ref in secret_refs:
            if not NAME_RE.match(str(ref)):
                raise ValueError("secret_references must be opaque reference names only")
        self.environments[env] = dict(payload, environment=env)
        return {"environment": env}

    def _apply_plan(self, payload):
        env = str(payload.get("environment", "")).strip()
        change_id = str(payload.get("change_id", "")).strip()
        requested_by = str(payload.get("requested_by", "")).strip()
        if env not in ENVIRONMENTS:
            raise ValueError(f"environment must be one of {ENVIRONMENTS}")
        if not change_id or not requested_by:
            raise ValueError("plan requires change_id and requested_by")
        actions = payload.get("actions") or []
        if not isinstance(actions, list) or not actions:
            raise ValueError("plan must declare at least one action (the diff)")
        for action in actions:
            if action.get("action") not in PLAN_ACTIONS:
                raise ValueError(f"plan action must be one of {PLAN_ACTIONS}")
            if not str(action.get("resource", "")).strip():
                raise ValueError("plan action requires a resource name")
        validation = payload.get("validation") or {}
        for kind in VALIDATION_KINDS:
            if validation.get(kind) not in ("pass", "fail"):
                raise ValueError(f"plan validation.{kind} must be declared pass/fail")
        plan = dict(payload, environment=env, change_id=change_id,
                    requested_by=requested_by, approvals=[])
        self.plans[change_id] = plan
        return {"change_id": change_id}

    def _apply_approval(self, payload):
        change_id = str(payload.get("change_id", "")).strip()
        approver = str(payload.get("approver", "")).strip()
        if change_id not in self.plans:
            raise ValueError("approval references an unknown plan")
        if not approver:
            raise ValueError("approver is required")
        if approver == self.plans[change_id]["requested_by"]:
            raise ValueError("approver must differ from the plan requester")
        self.plans[change_id]["approvals"].append(
            {"approver": approver, "destroy_approved": bool(payload.get("destroy_approved"))})
        return {"change_id": change_id, "approver": approver}

    def _apply_drift(self, payload):
        env = str(payload.get("environment", "")).strip()
        if env not in ENVIRONMENTS:
            raise ValueError(f"environment must be one of {ENVIRONMENTS}")
        if not str(payload.get("resource", "")).strip():
            raise ValueError("drift observation requires a resource")
        if not isinstance(payload.get("drifted"), bool):
            raise ValueError("drifted must be declared true/false")
        if _parse_ts(payload.get("observed_at")) is None:
            raise ValueError("drift observed_at timestamp is required")
        self.drift.append(dict(payload, environment=env))
        return {"resource": payload["resource"]}

    def _apply_reproducibility(self, payload):
        env = str(payload.get("environment", "")).strip()
        if env not in ENVIRONMENTS:
            raise ValueError(f"environment must be one of {ENVIRONMENTS}")
        if not str(payload.get("declared_by", "")).strip():
            raise ValueError("reproducibility evidence requires declared_by")
        if _parse_ts(payload.get("evidence_at")) is None:
            raise ValueError("reproducibility evidence_at timestamp is required")
        self.reproducibility[env] = dict(payload, environment=env)
        return {"environment": env}

    # -- evaluation -------------------------------------------------------
    def evaluate(self):
        now = self._now()
        blockers, warnings = [], []
        declared_categories = {m["category"] for m in self.modules.values()}
        for category in MODULE_CATEGORIES:
            if category not in declared_categories:
                blockers.append(f"no module declared for category: {category}")
        for env in ENVIRONMENTS:
            if env not in self.environments:
                blockers.append(f"environment not declared: {env}")
        for env, declaration in self.environments.items():
            for module in declaration.get("modules") or []:
                if module not in self.modules:
                    blockers.append(f"{env} references undeclared module: {module}")
            if not (declaration.get("outputs") or []):
                blockers.append(f"{env} declares no infrastructure outputs")
            state = declaration.get("state") or {}
            for field in ("storage", "access_control"):
                if not str(state.get(field, "")).strip():
                    blockers.append(f"{env} state.{field} not declared")
            if env in STRICT_ENVIRONMENTS:
                if state.get("locking") is not True:
                    blockers.append(f"{env} state locking not declared enabled")
                if state.get("backup") is not True:
                    blockers.append(f"{env} state backup not declared enabled")
                if declaration.get("immutable") is not True:
                    blockers.append(f"{env} immutable infrastructure not declared")
            evidence = self.reproducibility.get(env)
            if evidence is None:
                blockers.append(f"{env} has no reproducibility evidence")
            else:
                age = _age_days(evidence.get("evidence_at"), now)
                if age is None or age > self.config.evidence_max_age_days:
                    blockers.append(f"{env} reproducibility evidence is stale")
                if evidence.get("clean_environment") is not True:
                    blockers.append(f"{env} reproducibility not from a clean environment")
                if evidence.get("health_checks_passed") is not True:
                    blockers.append(f"{env} reproducibility health checks not passed")
        for change_id, plan in self.plans.items():
            failed = [k for k in VALIDATION_KINDS
                      if (plan.get("validation") or {}).get(k) != "pass"]
            if failed:
                blockers.append(f"plan {change_id} validation not passing: {failed}")
            destructive = [a for a in plan.get("actions") or []
                           if a.get("action") in ("delete", "replace")]
            if plan["environment"] == "production":
                if not plan.get("approvals"):
                    blockers.append(f"production plan {change_id} has no independent approval")
                if destructive and not any(a.get("destroy_approved")
                                           for a in plan.get("approvals") or []):
                    blockers.append(
                        f"production plan {change_id} destroys/replaces resources "
                        "without explicit destroy approval")
            elif destructive:
                warnings.append(f"plan {change_id} destroys/replaces resources in "
                                f"{plan['environment']}")
        latest_drift = {}
        for observation in self.drift:
            key = (observation["environment"], observation["resource"])
            if key not in latest_drift or (
                    _parse_ts(observation["observed_at"])
                    > _parse_ts(latest_drift[key]["observed_at"])):
                latest_drift[key] = observation
        for (env, resource), observation in latest_drift.items():
            if observation.get("drifted"):
                blockers.append(f"unresolved drift in {env}: {resource}")
            age = _age_days(observation.get("observed_at"), now)
            if age is None or age > self.config.drift_max_age_days:
                warnings.append(f"drift observation stale for {env}: {resource}")
        insufficient = not self.modules and not self.environments
        return {
            "ready": not blockers and not insufficient,
            "status": "insufficient data" if insufficient else (
                "ready" if not blockers else "blocked"),
            "blockers": sorted(blockers),
            "warnings": sorted(warnings),
            "modules": sorted(self.modules),
            "environments": sorted(self.environments),
            "plans": sorted(self.plans),
            "cost": 0.0,
            "disclaimer": DISCLAIMER,
        }

    def dashboard(self):
        evaluation = self.evaluate()
        return {
            "status": evaluation["status"],
            "ready": evaluation["ready"],
            "module_categories_declared": sorted(
                {m["category"] for m in self.modules.values()}),
            "module_categories_required": list(MODULE_CATEGORIES),
            "environments_declared": evaluation["environments"],
            "plans_declared": evaluation["plans"],
            "blockers": evaluation["blockers"],
            "cost": 0.0,
            "disclaimer": DISCLAIMER,
        }
