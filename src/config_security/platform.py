"""Declared config-security baseline with fail-closed gate (issue #95).

Distinct from #155 (runtime config/secrets wiring), #121 (secret reference
lifecycle) and #144 (environment parity): this layer owns typed loading,
secret wrapping/redaction and leakage prevention. Declarations carry
metadata only -- never values. Empty = "insufficient data".
"""
from __future__ import annotations

from datetime import datetime, timezone

from .config import ConfigSecurityConfig
from .core import CATEGORIES, scan_for_leakage
from .store import JsonlStore, assert_no_secrets

CAPABILITIES = (
    "typed_configuration", "secrets_separated", "environment_variables",
    "substitutable_secret_provider", "no_hardcoded_secrets",
    "env_example_safe", "gitignore_reviewed", "commit_protection",
    "secret_validation", "required_optional_defined", "secure_defaults",
    "fail_fast", "logs_redacted", "exceptions_redacted", "api_redacted",
    "observability_redacted", "fixtures_reviewed", "mocks_reviewed",
    "no_real_secrets_in_tests", "documentation",
)
DISCLAIMER = ("ready means the declared baseline was reviewed; it does not "
              "prove no secret exists anywhere in code, logs or history.")


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


class ConfigSecurityPlatform:
    def __init__(self, config: ConfigSecurityConfig | None = None,
                 store: JsonlStore | None = None):
        self.config = config or ConfigSecurityConfig()
        self.store = store or JsonlStore(self.config.store_path)
        self._declaration: dict | None = None
        for record in self.store.load():
            if record.get("kind") == "declaration":
                self._declaration = record

    def declare(self, payload: dict) -> dict:
        assert_no_secrets(payload)
        items = payload.get("items") or []
        for item in items:
            if item.get("category") not in CATEGORIES:
                raise ValueError("item category must be public/private/secret")
            if not item.get("name") or not item.get("env_name"):
                raise ValueError("item requires name and env_name")
            if item["category"] == "secret" and item.get("default") is not None:
                raise ValueError("secret items cannot declare a default")
        record = {
            "kind": "declaration",
            "declared_by": payload.get("declared_by"),
            "approved_by": payload.get("approved_by"),
            "declared_at": payload.get("declared_at"),
            "items": items,
            "capabilities": list(payload.get("capabilities") or []),
            "provider": payload.get("provider"),
        }
        self.store.append(record)
        self._declaration = record
        return record

    def scan(self, text: str) -> dict:
        findings = scan_for_leakage(text)
        return {"findings": findings, "clean": not findings}

    def gate(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        declaration = self._declaration
        if not declaration or not declaration.get("items"):
            return {"status": "insufficient data", "ready": False,
                    "blockers": ["no declaration"], "disclaimer": DISCLAIMER}
        blockers = []
        categories = {item["category"] for item in declaration["items"]}
        for category in CATEGORIES:
            if category not in categories:
                blockers.append(f"no {category} configuration declared")
        missing = [c for c in CAPABILITIES
                   if c not in declaration.get("capabilities", [])]
        blockers += [f"capability not declared: {c}" for c in missing]
        if not declaration.get("provider"):
            blockers.append("no config/secret provider declared")
        declared_by = declaration.get("declared_by")
        approved_by = declaration.get("approved_by")
        if not declared_by or not approved_by or declared_by == approved_by:
            blockers.append("independent approval required")
        declared_at = declaration.get("declared_at")
        if not declared_at:
            blockers.append("declared_at required")
        else:
            age_days = (now - _parse_time(declared_at)).days
            if age_days > self.config.declaration_max_age_days:
                blockers.append("declaration stale")
        return {"status": "ready" if not blockers else "blocked",
                "ready": not blockers, "blockers": blockers,
                "disclaimer": DISCLAIMER}

    def summary(self) -> dict:
        declaration = self._declaration or {}
        items = declaration.get("items") or []
        counts = {category: sum(1 for i in items
                                 if i.get("category") == category)
                  for category in CATEGORIES}
        return {"items_declared": len(items), "by_category": counts,
                "provider": declaration.get("provider"),
                "gate": self.gate()}
