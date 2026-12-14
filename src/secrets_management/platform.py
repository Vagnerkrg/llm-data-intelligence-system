"""Inventory, lifecycle evaluation and rotation planning.

Planning only: this package never reads, creates, rotates or revokes a
real secret. Rotation plans are checklists for a human/CI to execute in
the provider, with approval required in strict environments.
"""
from __future__ import annotations
from datetime import datetime, timedelta, timezone

from .config import STRICT_ENVIRONMENTS, SecretsConfig
from .models import SecretReference, reject_secret_fields
from .store import AuditStore

def _now(now=None):
    return now or datetime.now(timezone.utc)

class SecretsPlatform:
    def __init__(self, config=None, store=None):
        self.config = config or SecretsConfig.from_env()
        self.store = store or AuditStore(self.config.store_path)
        self.references = {}          # (environment, name) -> SecretReference
        self.expected = {}            # environment -> set of names
        for record in self.store.replay():
            self._apply(record, record_event=False)

    # -- registration -------------------------------------------------
    def _apply(self, record, record_event=True):
        kind, payload = record["type"], record["payload"]
        if kind == "reference_declared":
            ref = SecretReference.from_payload(payload)
            self.references[(ref.environment, ref.name)] = ref
        elif kind == "expected_declared":
            self.expected[payload["environment"]] = set(payload["names"])
        if record_event:
            self.store.append(kind, payload)

    def declare_reference(self, payload):
        ref = SecretReference.from_payload(payload)
        if ref.declared_at is None:
            ref.declared_at = _now()
        self._apply({"type": "reference_declared", "payload": ref.to_dict()})
        return {"declared": ref.name, "environment": ref.environment}

    def declare_expected(self, payload):
        reject_secret_fields(payload)
        env = str(payload.get("environment", "")).strip().lower()
        names = [str(n).strip() for n in payload.get("names", [])]
        if env not in STRICT_ENVIRONMENTS + ("development", "testing"):
            raise ValueError("unknown environment")
        if not names:
            raise ValueError("names must not be empty")
        self._apply({"type": "expected_declared",
                     "payload": {"environment": env, "names": names}})
        return {"environment": env, "expected": sorted(names)}

    # -- lifecycle ----------------------------------------------------
    def evaluate(self, ref, now=None):
        now = _now(now)
        issues = []
        if ref.compromised:
            issues.append("declared_compromised")
        if ref.environment in STRICT_ENVIRONMENTS and \
                ref.source_kind == "env_file":
            issues.append("strict_environment_uses_env_file")
        if ref.criticality == "critical" and ref.rotation_interval_days \
                and ref.rotation_interval_days > \
                self.config.max_critical_rotation_days:
            issues.append("critical_rotation_interval_too_long")
        base = ref.last_rotated_at or ref.issued_at
        next_due = None
        if base is not None and ref.rotation_interval_days:
            next_due = base + timedelta(days=ref.rotation_interval_days)
        if ref.expires_at is not None and ref.expires_at <= now:
            status = "expired"
        elif ref.compromised:
            status = "rotate_now"
        elif next_due is None and ref.expires_at is None:
            status = "insufficient data"   # no schedule declared
        else:
            deadline = min(d for d in (next_due, ref.expires_at) if d)
            if deadline <= now:
                status = "overdue"
            elif deadline <= now + timedelta(days=self.config.warn_days):
                status = "due_soon"
            else:
                status = "ok"
        stale = bool(ref.declared_at and (now - ref.declared_at).days
                     > self.config.max_inventory_age_days)
        if stale:
            issues.append("inventory_declaration_stale")
        return {
            "name": ref.name, "environment": ref.environment,
            "reference": ref.reference, "source_kind": ref.source_kind,
            "owner": ref.owner, "criticality": ref.criticality,
            "status": status, "issues": issues,
            "next_rotation_due": next_due.isoformat() if next_due else None,
            "expires_at": ref.expires_at.isoformat()
            if ref.expires_at else None,
            "age_days": ((now - base).days if base else None),
        }

    def isolation_violations(self):
        """Same reference pointer in two environments breaks isolation
        (production secrets must never be development secrets)."""
        by_ref = {}
        for ref in self.references.values():
            by_ref.setdefault(ref.reference, set()).add(ref.environment)
        return [{"reference": r, "environments": sorted(envs)}
                for r, envs in sorted(by_ref.items()) if len(envs) > 1]

    def missing_expected(self):
        missing = {}
        for env, names in self.expected.items():
            absent = sorted(n for n in names
                            if (env, n) not in self.references)
            if absent:
                missing[env] = absent
        return missing

    def dashboard(self, now=None):
        now = _now(now)
        if not self.references:
            return {"verdict": "insufficient data", "references": 0,
                    "cost": 0.0,
                    "note": "no secret references declared"}
        evaluated = [self.evaluate(r, now)
                     for r in self.references.values()]
        counts = {}
        for item in evaluated:
            counts[item["status"]] = counts.get(item["status"], 0) + 1
        violations = self.isolation_violations()
        missing = self.missing_expected()
        blocking = bool(violations or missing or any(
            i["status"] in ("expired", "overdue", "rotate_now")
            or i["issues"] for i in evaluated))
        unknown = counts.get("insufficient data", 0)
        verdict = ("action_required" if blocking
                   else "insufficient data" if unknown
                   else "attention" if counts.get("due_soon")
                   else "healthy")
        return {"verdict": verdict, "references": len(evaluated),
                "by_status": counts,
                "isolation_violations": violations,
                "missing_expected": missing, "cost": 0.0}

    def rotation_plan(self, payload, now=None):
        """Recommendation-only checklist. Never executes a rotation."""
        reject_secret_fields(payload)
        env = str(payload.get("environment", "")).strip().lower()
        name = str(payload.get("name", "")).strip()
        ref = self.references.get((env, name))
        if ref is None:
            return {"verdict": "insufficient data",
                    "note": f"no reference declared for {name} in {env}"}
        evaluation = self.evaluate(ref, now)
        steps = [
            "create the new secret version in the provider (outside this system)",
            "deploy the new reference to consumers: "
            + (", ".join(ref.consumers) or "none declared"),
            "verify health/readiness with the new version",
            "revoke the previous version in the provider",
            "update this inventory with the new reference and rotation date",
        ]
        if ref.compromised:
            steps.insert(0, "treat as incident: revoke first, then reissue")
        return {
            "name": name, "environment": env, "status": evaluation["status"],
            "requires_human_approval": env in STRICT_ENVIRONMENTS,
            "executes": False, "steps": steps, "cost": 0.0,
        }

    def alerts(self, now=None):
        now = _now(now)
        out = []
        for ref in self.references.values():
            ev = self.evaluate(ref, now)
            if ev["status"] != "ok" or ev["issues"]:
                out.append({"name": ref.name, "environment": ref.environment,
                            "status": ev["status"], "issues": ev["issues"]})
        for violation in self.isolation_violations():
            out.append({"status": "isolation_violation", **violation})
        return {"alerts": out, "cost": 0.0}
