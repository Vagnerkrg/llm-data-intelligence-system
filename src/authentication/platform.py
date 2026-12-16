"""Declared authentication baseline + fail-closed gate (issue #92).

Complements, never duplicates, the runtime API-key auth already in the
API (#171) and the architecture baseline of #91: this layer declares
which methods/endpoints/policies exist and whether the baseline is
complete. Without declarations the answer is "insufficient data".
"""
from __future__ import annotations

from .config import AuthenticationConfig
from .models import (AuthMethodDeclaration, EndpointProtection,
                     reject_secrets, utcnow)
from .store import JsonlStore

DISCLAIMER = ("Declared baseline only: ready means the authentication "
              "baseline is declared and approved, not that any endpoint "
              "is proven protected at runtime.")
REQUIRED_CAPABILITIES = (
    "identity_propagation", "observability_integration",
    "authentication_events", "failure_audit", "openapi_security_scheme",
    "externalized_configuration", "substitutable_mechanism",
)


class AuthenticationBaselinePlatform:
    def __init__(self, config: AuthenticationConfig | None = None,
                 store: JsonlStore | None = None, clock=utcnow):
        self._config = config or AuthenticationConfig()
        self._store = store or JsonlStore(self._config.store_path)
        self._clock = clock
        self._methods: dict[str, AuthMethodDeclaration] = {}
        self._endpoints: dict[str, EndpointProtection] = {}
        self._capabilities: dict[str, dict] = {}
        for record in self._store.records:
            self._replay(record)

    # -- declarations -------------------------------------------------
    def declare_method(self, payload: dict) -> dict:
        reject_secrets(payload)
        declaration = AuthMethodDeclaration(**payload)
        self._methods[declaration.method] = declaration
        self._store.append({"kind": "auth_method", **payload,
                            "at": self._clock().isoformat()})
        return {"method": declaration.method, "declared": True}

    def declare_endpoint(self, payload: dict) -> dict:
        reject_secrets(payload)
        endpoint = EndpointProtection(**payload)
        self._endpoints[endpoint.path] = endpoint
        record = dict(payload)
        record["methods"] = list(endpoint.methods)
        self._store.append({"kind": "endpoint_protection", **record,
                            "at": self._clock().isoformat()})
        return {"path": endpoint.path, "protected": endpoint.protected}

    def declare_capability(self, payload: dict) -> dict:
        reject_secrets(payload)
        name = payload.get("capability", "")
        if name not in REQUIRED_CAPABILITIES:
            raise ValueError(f"unknown capability: {name}")
        if not str(payload.get("declared_by", "")).strip():
            raise ValueError("declared_by is required")
        self._capabilities[name] = dict(payload)
        self._store.append({"kind": "auth_capability", **payload,
                            "at": self._clock().isoformat()})
        return {"capability": name, "declared": True}

    # -- evaluation ---------------------------------------------------
    def evaluate(self) -> dict:
        blockers: list[str] = []
        if not self._methods and not self._endpoints and not self._capabilities:
            return {"status": "insufficient data", "ready": False,
                    "blockers": ["no authentication baseline declared"],
                    "disclaimer": DISCLAIMER, "cost": 0.0}
        approved = [m for m in self._methods.values()
                    if m.approved_by and m.approved_by != m.declared_by]
        if not approved:
            blockers.append("no auth method approved by a second person")
        for method in self._methods.values():
            if not method.config_reference:
                blockers.append(
                    f"method {method.method}: configuration not externalized "
                    "(config_reference missing)")
            if method.expiry_policy_hours is None:
                blockers.append(
                    f"method {method.method}: credential expiry policy "
                    "not declared")
            if not method.substitutable:
                blockers.append(
                    f"method {method.method}: mechanism not substitutable")
        if not self._endpoints:
            blockers.append("no endpoint protection declared")
        for endpoint in self._endpoints.values():
            if endpoint.protected and not endpoint.methods:
                blockers.append(
                    f"endpoint {endpoint.path}: protected without methods")
            if not endpoint.protected and not endpoint.public_justification:
                blockers.append(
                    f"endpoint {endpoint.path}: public without justification")
            for method in endpoint.methods:
                if method not in self._methods:
                    blockers.append(
                        f"endpoint {endpoint.path}: undeclared method {method}")
        for capability in REQUIRED_CAPABILITIES:
            if capability not in self._capabilities:
                blockers.append(f"capability not declared: {capability}")
        ready = not blockers
        return {"status": "ready" if ready else "not_ready", "ready": ready,
                "blockers": blockers, "disclaimer": DISCLAIMER, "cost": 0.0}

    def dashboard(self) -> dict:
        evaluation = self.evaluate()
        return {"methods": sorted(self._methods),
                "endpoints": sorted(self._endpoints),
                "capabilities": sorted(self._capabilities),
                **evaluation}

    def _replay(self, record: dict) -> None:
        kind = record.get("kind")
        payload = {k: v for k, v in record.items()
                   if k not in ("kind", "at")}
        try:
            if kind == "auth_method":
                declaration = AuthMethodDeclaration(**payload)
                self._methods[declaration.method] = declaration
            elif kind == "endpoint_protection":
                endpoint = EndpointProtection(**payload)
                self._endpoints[endpoint.path] = endpoint
            elif kind == "auth_capability":
                self._capabilities[payload["capability"]] = payload
        except (TypeError, ValueError, KeyError):
            return  # corrupt/legacy record never breaks startup
