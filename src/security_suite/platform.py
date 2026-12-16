"""Declared-evidence gate for the security test suite (issue #99).

The gate never runs tests and never invents results: it is ready only
when a fresh, independently approved declaration reports every required
scenario passed and the full suite passed. Empty = "insufficient data".
Ready means declared evidence exists; it does not prove no bypass exists.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .catalog import ALL_SCENARIOS, REQUIRED_SCENARIOS
from .config import SecuritySuiteConfig
from .store import JsonlStore, reject_secret_fields

DISCLAIMER = ("ready means a fresh approved declaration reports every "
              "required scenario passed; it does not prove that no "
              "security boundary bypass exists")


def _parse(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class SecuritySuitePlatform:
    def __init__(self, config: SecuritySuiteConfig | None = None,
                 store: JsonlStore | None = None):
        self.config = config or SecuritySuiteConfig()
        self.store = store or JsonlStore(self.config.store_path)
        declarations = [r for r in self.store.records
                        if r.get("kind") == "security_suite_declaration"]
        self._declaration = declarations[-1] if declarations else None

    def declare(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("declaration must be a mapping")
        reject_secret_fields({k: v for k, v in payload.items()
                              if k != "results"})
        results = payload.get("results") or {}
        if not isinstance(results, dict):
            raise ValueError("results must map scenario -> passed/failed")
        unknown = sorted(set(results) - set(ALL_SCENARIOS))
        if unknown:
            raise ValueError(f"unknown scenarios: {unknown}")
        for scenario, status in results.items():
            if status not in ("passed", "failed"):
                raise ValueError(
                    f"scenario {scenario} status must be passed/failed")
        record = {
            "kind": "security_suite_declaration",
            "declared_by": payload.get("declared_by"),
            "approved_by": payload.get("approved_by"),
            "declared_at": payload.get("declared_at"),
            "full_suite_passed": payload.get("full_suite_passed") is True,
            # Stored as a list so scenario names are values, never keys.
            "results": [{"scenario": name, "status": results[name]}
                        for name in ALL_SCENARIOS if name in results],
        }
        reject_secret_fields({k: v for k, v in record.items()
                              if k != "results"})
        self.store.append(record)
        self._declaration = record
        return self.gate()

    def gate(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        if not self._declaration:
            return {"ready": False, "status": "insufficient data",
                    "blockers": ["no declaration"],
                    "disclaimer": DISCLAIMER, "cost": 0.0}
        declaration = self._declaration
        results = {item["scenario"]: item["status"]
                   for item in declaration.get("results", [])}
        blockers = []
        missing = [s for s in ALL_SCENARIOS if s not in results]
        failed = [s for s in ALL_SCENARIOS if results.get(s) == "failed"]
        if missing:
            blockers.append(f"missing scenarios: {missing}")
        if failed:
            blockers.append(f"failed scenarios: {failed}")
        if not declaration.get("full_suite_passed"):
            blockers.append("full suite not declared passed")
        declared_by = declaration.get("declared_by")
        approved_by = declaration.get("approved_by")
        if not declared_by or not approved_by or declared_by == approved_by:
            blockers.append("independent approval required")
        declared_at = _parse(declaration.get("declared_at"))
        if declared_at is None:
            blockers.append("declared_at required")
        elif declared_at > now or now - declared_at > timedelta(
                days=self.config.declaration_max_age_days):
            blockers.append("declaration stale or in the future")
        return {"ready": not blockers,
                "status": "ready" if not blockers else "blocked",
                "blockers": blockers,
                "passed": sum(1 for s in ALL_SCENARIOS
                              if results.get(s) == "passed"),
                "required": len(ALL_SCENARIOS),
                "disclaimer": DISCLAIMER, "cost": 0.0}

    def summary(self) -> dict:
        return {"gate": self.gate(),
                "areas": {area: list(scenarios) for area, scenarios
                          in REQUIRED_SCENARIOS.items()},
                "cost": 0.0}
