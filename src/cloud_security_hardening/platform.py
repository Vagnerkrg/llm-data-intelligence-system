"""Declared cloud security architecture & hardening baseline (issue #130).

Complements #148 (posture findings), #156 (networking), #121 (secret
references), #120/#124 (container/image) without duplicating them: this
module records zones/trust boundaries, public vs private services, least-
privilege access policies, identity principals, encryption/key-rotation
declarations, scanning/monitoring/procedure controls and a fail-closed
baseline gate. It performs no scan, contacts no cloud, changes no IAM or
firewall, and never claims absolute security.
"""
from __future__ import annotations

from .config import (CONTROL_CATEGORIES, CONTROL_STATUSES, ENVIRONMENTS,
                     PRINCIPAL_TYPES, PRIVATE_ONLY_KINDS, SERVICE_KINDS,
                     STRICT_ENVIRONMENTS, ZONES, CloudSecurityConfig)
from .models import now_utc, parse_time, reject_secret_fields, require
from .store import CloudSecurityStore


class CloudSecurityPlatform:
    disclaimer = ("Declared baseline only: no external scan was performed "
                  "and a ready gate does not prove the infrastructure is secure.")

    def __init__(self, config=None, store=None, clock=None):
        self.config = config or CloudSecurityConfig()
        self.store = store if store is not None else CloudSecurityStore(
            self.config.store_path)
        self.clock = clock or now_utc
        self.services = {}
        self.policies = {}
        self.controls = {}
        self.key_management = None
        for record in self.store.load():
            self._apply(record["kind"], record["payload"], persist=False)

    # -- declarations -----------------------------------------------------
    def declare_service(self, payload):
        return self._apply("service", payload, persist=True)

    def declare_policy(self, payload):
        return self._apply("policy", payload, persist=True)

    def declare_control(self, payload):
        return self._apply("control", payload, persist=True)

    def declare_key_management(self, payload):
        return self._apply("key_management", payload, persist=True)

    def _apply(self, kind, payload, persist):
        payload = dict(reject_secret_fields(payload or {}))
        handler = {"service": self._service, "policy": self._policy,
                   "control": self._control,
                   "key_management": self._key_management}[kind]
        result = handler(payload)
        if persist:
            self.store.append(kind, payload)
        return result

    def _service(self, p):
        require(p, ("name", "kind", "zone", "exposure", "owner", "environment"))
        if p["kind"] not in SERVICE_KINDS:
            raise ValueError(f"unknown service kind: {p['kind']}")
        if p["zone"] not in ZONES:
            raise ValueError(f"unknown zone: {p['zone']}")
        if p["exposure"] not in ("public", "private"):
            raise ValueError("exposure must be public or private")
        if p["environment"] not in ENVIRONMENTS:
            raise ValueError(f"unknown environment: {p['environment']}")
        self.services[p["name"]] = p
        return p

    def _policy(self, p):
        require(p, ("name", "principal_type", "actions", "resources",
                    "environment", "owner"))
        if p["principal_type"] not in PRINCIPAL_TYPES:
            raise ValueError(f"unknown principal_type: {p['principal_type']}")
        if p["environment"] not in ENVIRONMENTS:
            raise ValueError(f"unknown environment: {p['environment']}")
        if not isinstance(p["actions"], list) or not p["actions"]:
            raise ValueError("actions must be a non-empty list")
        if not isinstance(p["resources"], list) or not p["resources"]:
            raise ValueError("resources must be a non-empty list")
        self.policies[p["name"]] = p
        return p

    def _control(self, p):
        require(p, ("category", "status", "owner", "reviewed_at"))
        if p["category"] not in CONTROL_CATEGORIES:
            raise ValueError(f"unknown control category: {p['category']}")
        if p["status"] not in CONTROL_STATUSES:
            raise ValueError(f"unknown control status: {p['status']}")
        parse_time(p["reviewed_at"])
        if p["status"] == "not_applicable" and not p.get("justification"):
            raise ValueError("not_applicable requires justification")
        if p["status"] != "not_applicable" and not p.get("evidence_ref"):
            raise ValueError("implemented/defined control requires evidence_ref")
        self.controls[p["category"]] = p
        return p

    def _key_management(self, p):
        require(p, ("strategy", "owner", "key_rotation_days",
                    "secret_rotation_days", "credential_rotation_days"))
        for field in ("key_rotation_days", "secret_rotation_days",
                      "credential_rotation_days"):
            if float(p[field]) <= 0:
                raise ValueError(f"{field} must be positive")
        self.key_management = p
        return p

    # -- evaluation -------------------------------------------------------
    def evaluate(self, environment="production"):
        if environment not in ENVIRONMENTS:
            raise ValueError(f"unknown environment: {environment}")
        strict = environment in STRICT_ENVIRONMENTS
        blockers = []
        services = [s for s in self.services.values()
                    if s["environment"] == environment]
        policies = [p for p in self.policies.values()
                    if p["environment"] == environment]
        if not services or not policies or not self.controls \
                or self.key_management is None:
            return {"status": "insufficient data", "ready": False,
                    "environment": environment,
                    "blockers": ["insufficient data: services, policies, "
                                 "controls and key management must be declared"],
                    "control_coverage": self._coverage(),
                    "cost_usd": 0.0, "disclaimer": self.disclaimer}

        zones = {s["zone"] for s in services}
        for zone in ("edge", "application", "data"):
            if zone not in zones:
                blockers.append(f"zone not declared: {zone}")
        for s in services:
            name = s["name"]
            if s["kind"] in PRIVATE_ONLY_KINDS and s["exposure"] == "public":
                blockers.append(f"{name}: {s['kind']} must remain private")
            if s["zone"] == "data" and s["exposure"] == "public":
                blockers.append(f"{name}: data-zone service must remain private")
            if s["exposure"] == "public":
                if s.get("tls_enabled") is not True:
                    blockers.append(f"{name}: public service requires TLS")
                if s.get("auth_required") is not True:
                    blockers.append(f"{name}: public service requires authentication")
                if s["zone"] != "edge":
                    blockers.append(f"{name}: public service belongs in edge zone")
            if strict and s["kind"] in ("database", "storage", "backup"):
                if s.get("encryption_at_rest") is not True:
                    blockers.append(f"{name}: encryption at rest not declared")
            if strict and s.get("encryption_in_transit") is not True:
                blockers.append(f"{name}: encryption in transit not declared")

        principals = {p["principal_type"] for p in policies}
        for principal in ("cicd", "runtime", "admin"):
            if principal not in principals:
                blockers.append(f"access policy not declared: {principal}")
        for p in policies:
            name = p["name"]
            actions = [str(a).lower() for a in p["actions"]]
            resources = [str(r) for r in p["resources"]]
            if any(a in ("*", "admin", "*:*") or a.endswith(":*") for a in actions):
                blockers.append(f"{name}: wildcard/admin action violates least privilege")
            if any(r == "*" for r in resources):
                blockers.append(f"{name}: wildcard resource violates least privilege")
            if p["principal_type"] == "developer" and environment == "production" \
                    and any("admin" in a for a in actions):
                blockers.append(f"{name}: developer must not hold production admin")
            if p["principal_type"] == "runtime" and any(
                    a.startswith(("secrets:write", "iam:", "admin")) for a in actions):
                blockers.append(f"{name}: runtime privileges too broad")
            if p["principal_type"] == "admin":
                if p.get("mfa_required") is not True:
                    blockers.append(f"{name}: admin access requires MFA")
                if not p.get("approved_by") or p["approved_by"] == p["owner"]:
                    blockers.append(f"{name}: admin access needs independent approver")
                session = p.get("max_session_hours")
                if session is None or float(session) > self.config.max_admin_session_hours:
                    blockers.append(f"{name}: admin session exceeds limit")

        now = self.clock()
        for category in CONTROL_CATEGORIES:
            control = self.controls.get(category)
            if control is None:
                blockers.append(f"control not declared: {category}")
                continue
            age = (now - parse_time(control["reviewed_at"])).total_seconds() / 86400
            if age < 0 or age > self.config.evidence_max_age_days:
                blockers.append(f"control evidence stale: {category}")

        for field in ("key_rotation_days", "secret_rotation_days",
                      "credential_rotation_days"):
            if float(self.key_management[field]) > self.config.max_rotation_days:
                blockers.append(f"{field} exceeds rotation limit")

        return {"status": "ready" if not blockers else "blocked",
                "ready": not blockers, "environment": environment,
                "blockers": blockers, "control_coverage": self._coverage(),
                "services": len(services), "policies": len(policies),
                "cost_usd": 0.0, "disclaimer": self.disclaimer}

    def _coverage(self):
        declared = len([c for c in CONTROL_CATEGORIES if c in self.controls])
        return {"declared": declared, "required": len(CONTROL_CATEGORIES),
                "ratio": declared / len(CONTROL_CATEGORIES)}

    def dashboard(self):
        return {"services": self.services, "policies": self.policies,
                "controls": self.controls,
                "key_management": self.key_management,
                "evaluation": self.evaluate(), "cost_usd": 0.0,
                "disclaimer": self.disclaimer}
